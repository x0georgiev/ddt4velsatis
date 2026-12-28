"""Start the app: python -m ddt4velsatis"""
import argparse
import sys
import webbrowser
from pathlib import Path

from ddt4velsatis.car.definitions import load_definitions
from ddt4velsatis.car.vehicle import DEFINITION_FILES, Vehicle
from ddt4velsatis.link.demo import DemoTransport
from ddt4velsatis.link.readonly import ReadOnlyLink
from ddt4velsatis.recording.logs import LogStore
from ddt4velsatis.settings import database_places, recordings_folder
from ddt4velsatis.web.server import WebServer


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:  # some Windows consoles have no Cyrillic: show "?" instead of failing
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="ddt4velsatis",
                                     description="Диагностика за Vel Satis. Само демо режим: не се свързва с автомобил.")
    parser.add_argument("--database", type=Path, help="път до velsatis.zip")
    parser.add_argument("--logs", type=Path, help="папка за записите")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="без отваряне на браузъра")
    args = parser.parse_args(argv)

    places = [args.database] if args.database else database_places()
    database = next((p for p in places if p.is_file()), None)
    if database is None:
        sys.exit("Файлът velsatis.zip не е намерен. Търсено в: "
                 + ", ".join(dict.fromkeys(str(p.resolve()) for p in places)))

    ecus = load_definitions(database, DEFINITION_FILES)
    demo = DemoTransport(ecus)
    store = LogStore(args.logs or recordings_folder())
    try:
        server = WebServer(args.port, Vehicle(ReadOnlyLink(demo), ecus), demo, store)
    except OSError as error:
        sys.exit("Порт %d не може да се използва (%s). Опитайте с --port 8766" % (args.port, error))
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    print("Диагностика за Vel Satis (демо): %s\nНатиснете Ctrl+C за спиране." % url, flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.recorder.stop(wait=True)
        server.server_close()


if __name__ == "__main__":
    main()
