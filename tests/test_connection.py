# The tests replace parts of the app with stand-ins, which a type checker cannot follow
# pyright: reportAttributeAccessIssue=false, reportOptionalSubscript=false, reportOptionalMemberAccess=false
# pyright: reportCallIssue=false, reportArgumentType=false, reportOperatorIssue=false, reportIncompatibleMethodOverride=false
"""The way to the car: adapter, K-line, identification and every failure in between, without a car."""
import json
import socket
import threading
import time
from pathlib import Path

import pytest
from fake_adapter import FakeAdapter
from test_app import call, finish

import ddt4velsatis.web.server as web
from ddt4velsatis.car.definitions import Definition, Library, load_definitions
from ddt4velsatis.car.identify import Identity, match, read_identity
from ddt4velsatis.car.vehicle import (
    DEFINITION_FILES,
    EGR_SIGNALS,
    ENGINE_FILES,
    SIGNALS,
)
from ddt4velsatis.link.adapter import Adapter, AdapterLost, SocketPort, wifi_address
from ddt4velsatis.link.connection import Connection, NotConnected
from ddt4velsatis.link.demo import DEMO_IDENTITY, DEMO_VIN, DemoTransport
from ddt4velsatis.link.kline import KLine
from ddt4velsatis.link.readonly import EcuError, RequestBlocked
from ddt4velsatis.recording.logs import LogStore
from ddt4velsatis.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "velsatis.zip"
GOLDEN = json.loads((ROOT / "tests" / "golden" / "kline.json").read_text(encoding="utf-8"))
ERROR = "BUS INIT: ...ERROR"
ENGINE = {"21A9": "61 A9 01 02 03 04", "17FF00": "57 00", "21AA": "7F 21 22"}
ABS = {"17FF00": "57 01 50 35 41"}


@pytest.mark.parametrize("name, script", [
    ("healthy", {}),
    ("first_fast_init_fails", {"fast": [ERROR], "slow": [ERROR]}),
    ("only_slow_init_works", {"fast": [ERROR], "slow": ["BUS INIT: OK"]}),
    ("control_unit_silent", {"fast": [ERROR, ERROR], "slow": [ERROR]}),
])
def test_same_commands_as_the_original(name, script):
    """The original opens the session separately, after selecting the control unit. Here it is one step."""
    golden = GOLDEN[name]
    port = FakeAdapter({"7A": ENGINE, "01": ABS}, **script)
    line = KLine(Adapter(port))
    if not golden["select 7A"]["result"]:
        with pytest.raises(EcuError):
            line.request("7A", "21A9")
        assert port.sent == golden["select 7A"]["sent"]
        return
    for command in ENGINE:
        assert line.request("7A", command) == golden["request " + command]["result"].replace(" ", "")
    assert port.sent == golden["select 7A"]["sent"] + golden["session"]["sent"] + list(ENGINE)
    port.sent.clear()
    assert line.request("01", "17FF00") == golden["request ABS"]["result"].replace(" ", "")
    assert port.sent == golden["select 01"]["sent"] + ["10C0", "17FF00"]


@pytest.mark.parametrize("command", ["14FF00", "3B8100", "ATSP6", "ATMA", "ATPP00SV01", "ATSH7E0", "21A9\r14FF00",
                                     "ATSH817AF1\r14FF00", "3E", "", "ATBRD23"])
def test_the_adapter_refuses_everything_else(command):
    port = FakeAdapter()
    with pytest.raises(RequestBlocked):
        Adapter(port).send(command)
    assert port.sent == []


@pytest.mark.parametrize("printed, expected", [
    ("61 A9 01 02", "61A90102"), ("BUS INIT: OK\r61 A9 01 02", "61A90102"), ("61 A9 01\r02 03", "61A9010203"),
    ("7F 21 78\r7F 21 78\r61 A9 05", "61A905"), ("7F 21 12", "7F2112"),
])
def test_replies(printed, expected):
    assert KLine(Adapter(FakeAdapter({"7A": {"21A9": printed}}))).request("7A", "21A9") == expected


@pytest.mark.parametrize("printed", ["NO DATA", "STOPPED", "?", "7F 21 78", "BUS ERROR", "61 A9 0"])
def test_no_usable_reply_is_tried_once_more_and_then_left_alone(printed):
    port = FakeAdapter({"7A": {"21A9": printed, "21AA": "61 AA 01"}})
    line = KLine(Adapter(port))
    line.request("7A", "21AA")
    for _ in range(3):
        with pytest.raises(EcuError):
            line.request("7A", "21A9")
    assert port.sent.count("21A9") == 2 and port.sent.count("ATFI") == 2
    assert line.request("7A", "21AA") == "61AA01"


def test_a_session_that_ended_is_opened_again():
    port = FakeAdapter({"7A": ENGINE})
    line = KLine(Adapter(port))
    line.request("7A", "21A9")
    answer, dropped = port.answer, ["NO DATA"]
    port.answer = lambda command: dropped.pop() if command == "21A9" and dropped else answer(command)
    assert line.request("7A", "21A9") == "61A901020304"


@pytest.mark.parametrize("speed", [9600, 38400, 115200])
def test_the_speed_is_found(speed):
    port = FakeAdapter(speed=speed)
    assert Adapter(port).find(timeout=0.05) == ("ELM327 v1.5", speed)


def test_another_device_on_the_port_is_not_an_adapter():
    assert Adapter(FakeAdapter(identity="Hello")).find(timeout=0.05) == (None, None)


@pytest.mark.parametrize("text, expected", [("12.4V", 12.4), ("0.0V", 0.0), ("?", None), ("OK", None)])
def test_voltage(text, expected):
    assert Adapter(FakeAdapter(voltage=text)).voltage() == expected


def test_wifi_addresses():
    assert wifi_address("192.168.0.10:35000") == ("192.168.0.10", 35000)
    for bad in ("8.8.8.8:80", "192.168.0.10", "192.168.0.10:0", "192.168.0.10:99999", "example.com:80", "COM3", ""):
        assert wifi_address(bad) is None


def test_wifi_adapter():
    """The same conversation through a real network connection."""
    fake, listener = FakeAdapter({"7A": ENGINE}), socket.create_server(("127.0.0.1", 0))

    def serve():
        client, _ = listener.accept()
        with client:
            while True:
                data = client.recv(100)
                if not data or b"ATPC" in data:
                    return
                fake.write(data)
                client.sendall(fake.read(1000))

    threading.Thread(target=serve, daemon=True).start()
    adapter = Adapter(SocketPort("127.0.0.1", listener.getsockname()[1]))
    assert adapter.find() == ("ELM327 v1.5", None)
    assert KLine(adapter).request("7A", "21A9") == "61A901020304"
    with pytest.raises(AdapterLost):  # it hangs up
        adapter.send("ATPC")
        adapter.send("ATRV")
    adapter.close()
    listener.close()


INDEX = {
    "a.json": {"address": "7A", "ecuname": "A", "autoidents": [
        {"diagnostic_version": "24", "supplier_code": "037", "soft_version": "00CB", "version": "B000"},
        {"diagnostic_version": "24", "supplier_code": "037", "soft_version": "00CB", "version": "text"}]},
    "b.json": {"address": "7A", "ecuname": "B", "autoidents": [
        {"diagnostic_version": "24", "supplier_code": "037", "soft_version": "00CB", "version": "B300"}]},
    "c.json": {"address": "01", "ecuname": "C", "autoidents": [
        {"diagnostic_version": "24", "supplier_code": "037", "soft_version": "00CB", "version": "B200"}]},
}


@pytest.mark.parametrize("identity, expected", [
    (("24", "037", "00CB", "B300"), ("b.json", True)), (("24", "037", "00CB", "B001"), ("a.json", False)),
    (("24", "037", "00CB", "B2F0"), ("b.json", False)), (("20", "037", "00CB", "B000"), None),
    (("24", "DH5", "00CB", "B000"), None), (("24", "037", "00C1", "B000"), None),
])
def test_identification(identity, expected):
    assert match(INDEX, "7A", Identity(*identity)) == expected


def test_identity_is_read_from_the_right_bytes():
    assert read_identity(DEMO_IDENTITY) == Identity("24", "037", "00CB", "B200")
    with pytest.raises(EcuError):
        read_identity("6180" + "00" * 17)


@pytest.fixture(scope="module")
def database():
    if not DATABASE.exists():
        pytest.skip("velsatis.zip is not installed")
    return load_definitions(DATABASE, DEFINITION_FILES), Library(DATABASE)


def test_one_definition_serves_every_engine_variant(database):
    """The app reads all EDC15C versions with one file, so they must store everything in the same place."""
    variants = load_definitions(DATABASE, {name: name for name in ENGINE_FILES})
    reference = database[0]["7A"]
    used = [(s["request"], s["source"]) for s in SIGNALS + EGR_SIGNALS] + [("21AC", "Diag vanne EGR"), ("21DA00", "Status IMA"),
                                                                    ("17FF00", "Current Failure")]
    for command in ("21A0", "21DAFF"):
        used += [(command, name) for name in reference.find(command).positions]
    for name, variant in variants.items():
        assert isinstance(variant, Definition) and variant.endian == reference.endian
        for command, value in used:
            same = [(d.find(command).positions[value], d.values[value]) for d in (variant, reference)]
            if value == "Charge utilisée":  # its scale differs: read_egr() uses the raw number
                same = [(position, stored.bitscount, stored.signed) for position, stored in same]
            elif value.startswith("Valeur panne"):  # the names of the faults may differ
                same = [(position, stored.bitscount) for position, stored in same]
            assert same[0] == same[1], (name, command, value)


def wait_for(connection, *states):
    deadline = time.monotonic() + 10
    while connection.state not in states and time.monotonic() < deadline:
        time.sleep(0.01)
    assert connection.state in states, connection.status()


@pytest.fixture
def link(database, tmp_path):
    """A connection whose adapter leads to the simulated car. link.port is the adapter in use."""
    ecus, library = database
    car = DemoTransport(ecus)
    options = {}

    def opener(address):
        if options.get("missing"):
            raise OSError("no such port")
        connection.port = FakeAdapter(car=options.get("car", car), **options.get("adapter", {}))
        connection.port.ignition_off = options.get("ignition_off", False)
        return connection.port

    connection = Connection(ecus, library, DemoTransport(ecus), Settings(tmp_path / "settings.json"), tmp_path / "log", opener)
    connection.idle, connection.retry, connection.probe, connection.options = 0.2, 0.1, 0.1, options
    yield connection
    connection.close()


def test_connecting(link, tmp_path):
    assert link.state == "none"  # nothing is read before the user chooses
    with pytest.raises(NotConnected):
        link.vehicle  # noqa: B018 - reading it raises
    link.disconnect("demo")
    assert link.mode == "demo" and link.vehicle.read_vin() == DEMO_VIN
    link.connect("COM5")
    wait_for(link, "connected")
    status = link.status()
    assert [step["state"] for step in status["steps"]] == ["ok"] * 6
    assert status["adapter"] == "ELM327 v1.5" and status["mode"] == "car" and status["error"] is None
    assert status["steps"][2]["detail"] == "12.4 V" and "B200" in status["steps"][4]["detail"]
    assert status["steps"][5]["detail"] == DEMO_VIN
    live = link.vehicle.read_live()
    assert live["errors"] == [] and live["values"]["coolant"] > 80
    assert all(s["error"] is None for s in link.vehicle.health_check()["systems"])
    assert (link.settings.get("address"), link.settings.get("speed")) == ("COM5", 38400)
    log = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "log").iterdir())
    assert "21A9 > 61 A9" in log
    port = link.port
    link.disconnect()
    with pytest.raises(NotConnected):
        link.vehicle  # noqa: B018 - reading it raises
    link.close()
    assert port.closed and port.sent[-1] == "ATPC"
    link.disconnect("demo")
    assert link.vehicle.read_vin() == DEMO_VIN


class OtherEngine:
    def request(self, address, command):
        return DEMO_IDENTITY.replace(b"037 ".hex(), b"DH5 ".hex())


@pytest.mark.parametrize("options, failed, text", [
    ({"missing": True}, 0, "Портът не може да се отвори"),
    ({"adapter": {"identity": "Hello"}}, 1, "не отговаря ELM адаптер"),
    ({"ignition_off": True}, 3, "Включен ли е контактът"),
    ({"ignition_off": True, "adapter": {"voltage": "0.1V"}}, 3, "не получава напрежение"),
    ({"car": OtherEngine()}, 4, "не е от познатите"),
])
def test_each_failure_says_which_step_and_what_to_check(link, options, failed, text):
    link.options.update(options)
    link.connect("COM5")
    wait_for(link, "none")
    status = link.status()
    assert [step["state"] for step in status["steps"]] == ["ok"] * failed + ["failed"] + ["waiting"] * (5 - failed)
    assert text in status["error"]
    with pytest.raises(NotConnected):
        link.vehicle  # noqa: B018 - reading it raises


def test_an_unplugged_adapter_is_noticed_and_reconnected(link):
    link.connect("COM5")
    wait_for(link, "connected")
    first = link.port
    link.options["missing"] = True
    first.unplugged = True  # nobody is reading: the idle check must notice
    wait_for(link, "lost")
    with pytest.raises(NotConnected):
        link.vehicle  # noqa: B018 - reading it raises
    link.options["missing"] = False
    wait_for(link, "connected")
    assert link.port is not first and link.vehicle.read_live()["errors"] == []


def test_disconnecting_while_trying_again(link):
    link.connect("COM5")
    wait_for(link, "connected")
    link.options["missing"] = True
    link.port.unplugged = True
    wait_for(link, "lost")
    link.disconnect()
    link.options["missing"] = False
    time.sleep(0.4)
    assert link.state == "none"


def test_a_new_connection_replaces_the_old_one(link):
    link.connect("COM5")
    link.connect("COM6")
    wait_for(link, "connected")
    time.sleep(0.3)
    assert link.state == "connected" and link.address == "COM6"


def test_ignition_off_while_connected_is_not_a_lost_adapter(link):
    link.connect("COM5")
    wait_for(link, "connected")
    link.port.ignition_off = True
    live = link.vehicle.read_live()
    assert set(live["values"].values()) == {None} and len(live["errors"]) == 6
    assert link.port.sent.count("ATFI") <= 3  # one failed attempt is enough for the whole page
    assert link.state == "connected"


def test_recording_from_the_car_through_the_server(link, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "list_ports", lambda: [{"address": "COM5", "name": "COM5"}])
    server = web.WebServer(0, link, LogStore(tmp_path / "recordings"))
    server.recorder.interval = 0.02
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        def post(path, **body):
            return call(server, "POST", path, json.dumps(body), **{"Content-Type": "application/json"})[0]

        assert json.loads(call(server, "GET", "/api/ports")[1])["ports"] == [{"address": "COM5", "name": "COM5"}]
        for bad in ("COM9", "8.8.8.8:80", "", None, 5):
            assert post("/api/connect", address=bad) == 400
        assert link.state == "none"
        assert post("/api/connect", address="COM5") == 202
        wait_for(link, "connected")
        assert call(server, "GET", "/api/live")[0] == 200
        assert post("/api/record", seconds=60) == 201
        deadline = time.monotonic() + 5
        while not (server.recorder.latest and server.recorder._state["elapsed"] > 0.1) and time.monotonic() < deadline:
            time.sleep(0.01)
        link.options["missing"] = True
        link.port.unplugged = True
        finish(server.recorder)
        wait_for(link, "lost")
        assert "Записаното дотук е запазено" in server.recorder.last["error"]
        assert server.recorder.last["reason"] == "lost"
        log = server.store.load(server.recorder.last["id"])
        assert (log["mode"], log["scenario"], log["reason"]) == ("car", None, "lost") and log["samples"]
        assert call(server, "GET", "/api/logs/" + log["id"])[0] == 200
        for path in ("/api/live", "/api/faults"):
            assert call(server, "GET", path)[0] == 409
        assert post("/api/record", seconds=60) == 409
        assert post("/api/demo") == 200 and call(server, "GET", "/api/live")[0] == 200
    finally:
        server.shutdown()
        server.server_close()


def test_open_tabs_share_the_readings(link):
    link.connect("COM5")
    wait_for(link, "connected")
    server = web.WebServer(0, link, None)
    link.port.sent.clear()
    threads = [threading.Thread(target=server.read, args=("read_live",)) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    server.server_close()
    assert link.port.sent.count("21A9") == 1
