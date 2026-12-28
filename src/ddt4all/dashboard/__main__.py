"""Start the dashboard: python -m ddt4all.dashboard"""
import argparse
import sys
import webbrowser
from pathlib import Path

from ddt4all.dashboard.demo import DemoTransport
from ddt4all.dashboard.logs import LogStore
from ddt4all.dashboard.readonly import ReadOnlyLink
from ddt4all.dashboard.server import Dashboard
from ddt4all.dashboard.vehicle import Vehicle, load_definitions
from ddt4all.file_manager import get_config_dir, get_dir


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:  # some Windows consoles have no Cyrillic: show "?" instead of failing
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="python -m ddt4all.dashboard",
                                     description="Диагностика за Vel Satis. Само демо режим: не се свързва с автомобил.")
    parser.add_argument("--database", type=Path, help="път до ecu.zip")
    parser.add_argument("--logs", type=Path, help="папка за записите")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="без отваряне на браузъра")
    args = parser.parse_args(argv)

    places = [args.database] if args.database else [Path("ecu.zip"), get_config_dir() / "ecu.zip"]
    database = next((p for p in places if p.is_file()), None)
    if database is None:
        sys.exit("Файлът ecu.zip не е намерен. Търсено в: " + ", ".join(str(p.resolve()) for p in places))

    ecus = load_definitions(database)
    demo = DemoTransport(ecus)
    store = LogStore(args.logs or get_dir("json") / "dashboard_logs")
    try:
        server = Dashboard(args.port, Vehicle(ReadOnlyLink(demo), ecus), demo, store)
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
