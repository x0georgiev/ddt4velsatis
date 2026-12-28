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
        if isinstance(stream, io.TextIOWrapper):  # some Windows consoles have no Cyrillic: show "?" instead of failing
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="ddt4velsatis",
                                     description="Диагностика за Vel Satis. Започва с демо данни.")
    parser.add_argument("--database", type=Path, help="път до velsatis.zip")
    parser.add_argument("--logs", type=Path, help="папка за записите")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="без отваряне на браузъра")
    args = parser.parse_args(argv)

    if args.port and is_running(args.port):
        url = f"http://127.0.0.1:{args.port}/"
        print(f"Програмата вече работи: {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return

    places = [args.database] if args.database else database_places()
    database = next((p for p in places if p.is_file()), None)
    if database is None:
        sys.exit("Файлът velsatis.zip не е намерен. Търсено в: "
                 + ", ".join(dict.fromkeys(str(p.resolve()) for p in places)))

    ecus = load_definitions(database, DEFINITION_FILES)
    connection = Connection(ecus, Library(database), DemoTransport(ecus),
                            Settings(data_folder() / "settings.json"), log_folder())
    store = LogStore(args.logs or recordings_folder())
    try:
        server = WebServer(args.port, connection, store)
    except OSError as error:
        sys.exit(f"Порт {args.port} не може да се използва ({error}). Опитайте с --port 8766")
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Диагностика за Vel Satis: {url}\nНатиснете Ctrl+C за спиране.", flush=True)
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
