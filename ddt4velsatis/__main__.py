"""Start the app: python -m ddt4velsatis"""
import argparse
import http.client
import io
import json
import sys
import webbrowser
from pathlib import Path

from ddt4velsatis.car.definitions import Library, load_definitions
from ddt4velsatis.car.vehicle import DEFINITION_FILES
from ddt4velsatis.link.connection import Connection
from ddt4velsatis.link.demo import DemoTransport
from ddt4velsatis.recording.logs import LogStore
from ddt4velsatis.settings import (
    Settings,
    data_folder,
    database_places,
    log_folder,
    recordings_folder,
)
from ddt4velsatis.web.server import WebServer


def is_running(port):
    """Is the app already open on this port? Then a second start only needs to show it."""
    try:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        connection.request("GET", "/api/status")
        return "connection" in json.loads(connection.getresponse().read())
    except (OSError, http.client.HTTPException, ValueError, TypeError):
        return False


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):  # some Windows consoles lack letters of a folder name: show "?" instead of failing
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="ddt4velsatis",
                                     description="Diagnostics for the Vel Satis. Starts with demo data.")
    parser.add_argument("--database", type=Path, help="path to velsatis.zip")
    parser.add_argument("--logs", type=Path, help="folder for the recordings")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args(argv)

    if args.port and is_running(args.port):
        url = f"http://127.0.0.1:{args.port}/"
        print(f"The app is already running: {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return

    places = [args.database] if args.database else database_places()
    database = next((p for p in places if p.is_file()), None)
    if database is None:
        sys.exit("velsatis.zip was not found. Looked in: "
                 + ", ".join(dict.fromkeys(str(p.resolve()) for p in places)))

    ecus = load_definitions(database, DEFINITION_FILES)
    connection = Connection(ecus, Library(database), DemoTransport(ecus),
                            Settings(data_folder() / "settings.json"), log_folder())
    store = LogStore(args.logs or recordings_folder())
    try:
        server = WebServer(args.port, connection, store)
    except OSError as error:
        sys.exit(f"Port {args.port} cannot be used ({error}). Try --port 8766")
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Diagnostics for the Vel Satis: {url}\nPress Ctrl+C to stop.", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.recorder.stop(wait=True)
        connection.close()
        server.server_close()


if __name__ == "__main__":
    main()
