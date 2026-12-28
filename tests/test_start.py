# The tests replace parts of the app with stand-ins, which a type checker cannot follow
# pyright: reportAttributeAccessIssue=false, reportOptionalSubscript=false, reportOptionalMemberAccess=false
# pyright: reportCallIssue=false, reportArgumentType=false, reportOperatorIssue=false, reportIncompatibleMethodOverride=false
"""Starting the app: the start file, and a second start while it is running."""
import re
import threading
from pathlib import Path

import start
from ddt4velsatis import __main__ as app
from ddt4velsatis.car.definitions import Library
from ddt4velsatis.link.connection import Connection
from ddt4velsatis.link.demo import DemoTransport
from ddt4velsatis.recording.logs import LogStore
from ddt4velsatis.settings import Settings
from ddt4velsatis.web.server import WebServer

ROOT = Path(__file__).resolve().parents[1]


def test_the_start_file_installs_what_the_project_needs():
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^dependencies = \["(.+)"\]$', project, re.MULTILINE).group(1) == start.NEEDS


def test_the_windows_file_is_readable_by_windows():
    content = (ROOT / "start.bat").read_bytes()
    assert not content.startswith(b"\xef\xbb\xbf")
    assert content.count(b"\n") == content.count(b"\r\n") > 10
    # Windows loses its place in a file with Cyrillic text when it looks for a label
    assert not re.search(rb"(?im)^\s*:|goto|call :", content)


def test_a_second_start_only_opens_the_page(tmp_path, monkeypatch, capsys):
    connection = Connection({}, Library(), DemoTransport({}), Settings(tmp_path / "settings.json"), tmp_path / "log")
    server = WebServer(0, connection, LogStore(tmp_path))
    port, opened = server.server_address[1], []
    monkeypatch.setattr(app.webbrowser, "open", opened.append)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert app.main(["--port", str(port), "--database", "missing.zip"]) is None
    finally:
        server.shutdown()
        server.server_close()
    assert opened == [f"http://127.0.0.1:{port}/"] and "already running" in capsys.readouterr().out
    assert not app.is_running(port)


def test_black_window_is_english():
    for name in ("start.bat", "start.py", "ddt4velsatis/__main__.py"):
        assert (ROOT / name).read_text(encoding="utf-8").isascii(), name
