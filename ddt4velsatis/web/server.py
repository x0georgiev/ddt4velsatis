"""A small web server for the app, reachable from this computer only."""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ddt4velsatis.car.vehicle import (
    BY_ADDRESS,
    EGR_SIGNALS,
    EXTRA,
    SIGNALS,
    WHEEL_SIGNALS,
    relabel,
)
from ddt4velsatis.link.adapter import AdapterLost, list_ports, wifi_address
from ddt4velsatis.link.connection import MESSAGES, NotConnected
from ddt4velsatis.link.demo import SCENARIOS
from ddt4velsatis.link.readonly import EcuError
from ddt4velsatis.recording.analysis import analyse
from ddt4velsatis.recording.recorder import Busy, Recorder

STATIC = Path(__file__).resolve().parent / "static"
FILES = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/language.js": ("language.js", "text/javascript"),
    "/english.js": ("english.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/logo.svg": ("logo.svg", "image/svg+xml"),
}
MAX_BODY = 4096
MAX_SECONDS = 2 * 60 * 60
PAGES = {"/api/live": "read_live", "/api/egr": "read_egr", "/api/wheels": "read_wheels",
         "/api/history": "read_history", "/api/faults": "read_faults"}
UNITS = "/api/units/"
SHARED = ("read_live", "read_egr", "read_wheels")


def public(signal):
    return {k: signal[k] for k in ("key", "label", "unit", "digits")}


class WebServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let a second copy share the port with the first
    allow_reuse_address = os.name != "nt"

    def __init__(self, port, connection, store):
        self.connection, self.store = connection, store
        self.recorder = Recorder(store)
        self._reading = threading.Lock()
        self._latest = {}
        super().__init__(("127.0.0.1", port), Handler)

    def read(self, name, *details):
        """Read one page's data. The car answers one question at a time, so open tabs share the readings."""
        with self._reading:
            vehicle = self.connection.vehicle
            known = self._latest.get(name)
            if name in SHARED and known and known[0] is vehicle and time.monotonic() - known[1] < 0.5:
                return known[2]
            data = getattr(vehicle, name)(*details)
            if name in SHARED:
                self._latest[name] = vehicle, time.monotonic(), data
            return data

    def forget(self):
        self._latest = {}

    def status(self):
        return {**self.recorder.status(), "connection": self.connection.status()}


class Handler(BaseHTTPRequestHandler):
    server: WebServer  # pyright: ignore[reportIncompatibleVariableOverride]

    def log_message(self, format, *args):
        pass

    def reply(self, status, body, content_type="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def is_local(self):
        """Refuse other websites that try to reach this server through the browser."""
        port = self.server.server_port
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or origin in ["http://" + h for h in hosts])

    def do_GET(self):
        if not self.is_local():
            return self.reply(403, {"error": "Достъпът е само от този компютър"})
        server = self.server
        if self.path in FILES:
            name, content_type = FILES[self.path]
            return self.reply(200, (STATIC / name).read_bytes(), content_type)
        if self.path == "/api/info":
            return self.reply(200, {"scenarios": SCENARIOS, "scenario": server.connection.demo.scenario,
                                    "signals": [public(s) for s in SIGNALS],
                                    "other_signals": [public(s) for s in EGR_SIGNALS + WHEEL_SIGNALS + EXTRA],
                                    "units": [{"address": a, "name": s["name"]} for a, s in BY_ADDRESS.items()],
                                    "folder": str(server.store.folder)})
        if self.path == "/api/status":
            return self.reply(200, server.status())
        if self.path == "/api/ports":
            return self.reply(200, {"ports": list_ports(), "last": server.connection.settings.get("address")})
        reading = self.reading()
        if reading:
            if server.recorder.active:
                if self.path == "/api/live":
                    # Share the readings of the recording: the car is asked only once
                    return self.reply(200, server.recorder.latest)
                # Other requests between two readings would leave gaps in the log
                return self.reply(409, {"error": "Докато тече запис, тази страница не се чете, за да няма прекъсвания в записа."})
            try:
                return self.reply(200, server.read(*reading))
            except NotConnected as error:
                return self.reply(409, {"error": str(error)})
            except EcuError as error:
                return self.reply(409, {"error": f"Блокът не може да се прочете: {error}"})
            except AdapterLost:
                return self.reply(409, {"error": MESSAGES["lost"]})
        if self.path == "/api/logs":
            return self.reply(200, [self.summary(log) for log in server.store.all()])
        if self.path.startswith("/api/logs/"):
            try:
                log = server.store.load(self.path.rsplit("/", 1)[1])
                relabel(log["health_start"])
                relabel(log["health_end"])
                return self.reply(200, {"log": log, "analysis": analyse(log)})
            except (KeyError, ValueError):
                pass
        self.reply(404, {"error": "Не е намерено"})

    def reading(self):
        """What this path reads from the car, as arguments for WebServer.read, or None."""
        if self.path in PAGES:
            return (PAGES[self.path],)
        address, _, page = self.path[len(UNITS):].partition("/")
        if self.path.startswith(UNITS) and address in BY_ADDRESS and page in ("", "values"):
            return "read_values" if page else "read_unit", address
        return None

    @staticmethod
    def summary(log):
        analysis = analyse(log)
        found = {key: log[key] for key in ("id", "started", "mode", "scenario", "reason")}
        found["seconds"] = analysis["seconds"]
        found["attention"] = [c["name"] for c in analysis["checks"] if c["status"] == "attention"]
        found["not_judged"] = sum(c["status"] == "unknown" for c in analysis["checks"])
        return found

    def do_POST(self):
        if not self.is_local() or self.headers.get("Content-Type") != "application/json":
            return self.reply(403, {"error": "Достъпът е само от този компютър"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= MAX_BODY:
                self.close_connection = True
                return self.reply(413, {"error": "Заявката е празна или твърде голяма"})
            data = json.loads(self.rfile.read(length))
            server, recorder, connection = self.server, self.server.recorder, self.server.connection
            if recorder.active and self.path in ("/api/scenario", "/api/connect", "/api/disconnect", "/api/demo"):
                raise Busy("Спрете първо записа")
            if self.path == "/api/scenario":
                connection.demo.set_scenario(data["scenario"])
                server.forget()
                return self.reply(200, {"scenario": connection.demo.scenario})
            if self.path == "/api/connect":
                address = data["address"]
                if not isinstance(address, str):
                    raise ValueError("Изберете адаптер")
                if not wifi_address(address) and address not in [p["address"] for p in list_ports()]:
                    raise ValueError("Няма такъв порт. Обновете списъка или въведете WiFi адрес като 192.168.0.10:35000.")
                connection.connect(address)
                return self.reply(202, server.status())
            if self.path in ("/api/disconnect", "/api/demo"):
                connection.disconnect("demo" if self.path == "/api/demo" else "none")
                return self.reply(200, server.status())
            if self.path == "/api/record":
                seconds = data["seconds"]
                if type(seconds) is not int or not 1 <= seconds <= MAX_SECONDS:
                    raise ValueError("Изберете продължителност до два часа")
                recorder.start(connection.vehicle, seconds, connection.mode,
                               connection.demo.scenario if connection.mode == "demo" else None)
                return self.reply(201, server.status())
            if self.path == "/api/stop":
                recorder.stop()
                return self.reply(200, server.status())
        except (Busy, NotConnected) as error:
            return self.reply(409, {"error": str(error)})
        except (ValueError, KeyError, TypeError) as error:
            return self.reply(400, {"error": str(error)})
        self.reply(404, {"error": "Не е намерено"})
