"""A small web server for the app, reachable from this computer only."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ddt4velsatis.recording.analysis import analyse
from ddt4velsatis.link.demo import SCENARIOS
from ddt4velsatis.recording.recorder import Busy, Recorder
from ddt4velsatis.car.vehicle import EGR_SIGNALS, EXTRA, SIGNALS, WHEEL_SIGNALS, relabel

STATIC = Path(__file__).resolve().parent / "static"
FILES = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
MAX_BODY = 4096
MAX_SECONDS = 2 * 60 * 60


def public(signal):
    return {k: signal[k] for k in ("key", "label", "unit", "digits")}


class WebServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, vehicle, demo, store):
        self.vehicle, self.demo, self.store = vehicle, demo, store
        self.recorder = Recorder(vehicle, store)
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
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
        port = self.server.server_address[1]
        hosts = ("127.0.0.1:%d" % port, "localhost:%d" % port)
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
            return self.reply(200, {"mode": "demo", "scenarios": SCENARIOS, "scenario": server.demo.scenario,
                                    "signals": [public(s) for s in SIGNALS],
                                    "other_signals": [public(s) for s in EGR_SIGNALS + WHEEL_SIGNALS + EXTRA],
                                    "folder": str(server.store.folder)})
        if self.path == "/api/status":
            return self.reply(200, server.recorder.status())
        if self.path == "/api/live":
            # While recording, share its readings: the car is asked only once
            live = server.recorder.latest if server.recorder.active else server.vehicle.read_live()
            return self.reply(200, live)
        pages = {"/api/egr": server.vehicle.read_egr, "/api/wheels": server.vehicle.read_wheels,
                 "/api/history": server.vehicle.read_history}
        if self.path in pages:
            if server.recorder.active:
                # On a real car, other requests between two readings would leave gaps in the log
                return self.reply(409, {"error": "Докато тече запис, тази страница не се чете, за да няма прекъсвания в записа."})
            return self.reply(200, pages[self.path]())
        if self.path == "/api/faults":
            return self.reply(200, server.vehicle.health_check())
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
            recorder, demo = self.server.recorder, self.server.demo
            if self.path == "/api/scenario":
                if recorder.active:
                    raise Busy("Спрете записа, преди да смените ситуацията")
                demo.set_scenario(data["scenario"])
                return self.reply(200, {"scenario": demo.scenario})
            if self.path == "/api/record":
                seconds = data["seconds"]
                if type(seconds) is not int or not 1 <= seconds <= MAX_SECONDS:
                    raise ValueError("Изберете продължителност до два часа")
                recorder.start(seconds, "demo", demo.scenario)
                return self.reply(201, recorder.status())
            if self.path == "/api/stop":
                recorder.stop()
                return self.reply(200, recorder.status())
        except Busy as error:
            return self.reply(409, {"error": str(error)})
        except (ValueError, KeyError, TypeError) as error:
            return self.reply(400, {"error": str(error)})
        self.reply(404, {"error": "Не е намерено"})
