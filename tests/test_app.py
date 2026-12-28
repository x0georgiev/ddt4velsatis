# The tests replace parts of the app with stand-ins, which a type checker cannot follow
# pyright: reportAttributeAccessIssue=false, reportOptionalSubscript=false, reportOptionalMemberAccess=false
# pyright: reportCallIssue=false, reportArgumentType=false, reportOperatorIssue=false, reportIncompatibleMethodOverride=false
"""Tests of the app. Those that decode data need velsatis.zip, which is not in git."""
import http.client
import json
import threading
import time
from pathlib import Path

import pytest

from ddt4velsatis.car.definitions import Library, load_definitions
from ddt4velsatis.car.labels import fault_name
from ddt4velsatis.car.vehicle import (
    DEFINITION_FILES,
    EGR_SIGNALS,
    SIGNALS,
    SYSTEMS,
    WHEEL_SIGNALS,
    Vehicle,
    injector_code,
    relabel,
)
from ddt4velsatis.link.connection import Connection
from ddt4velsatis.link.demo import DEMO_VIN, SCENARIOS, DemoTransport
from ddt4velsatis.link.readonly import (
    ALLOWED_REQUESTS,
    EcuError,
    ReadOnlyLink,
    RequestBlocked,
)
from ddt4velsatis.recording.analysis import analyse, stretches
from ddt4velsatis.recording.logs import LogStore
from ddt4velsatis.recording.recorder import Busy, Recorder
from ddt4velsatis.settings import Settings
from ddt4velsatis.web.server import WebServer

DATABASE = Path(__file__).resolve().parents[1] / "velsatis.zip"


class FakeTransport:
    def __init__(self, reply=""):
        self.sent, self.reply = [], reply

    def request(self, address, command):
        self.sent.append((address, command))
        return self.reply


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture(scope="module")
def ecus():
    if not DATABASE.exists():
        pytest.skip("velsatis.zip is not installed")
    return load_definitions(DATABASE, DEFINITION_FILES)


@pytest.fixture
def car(ecus):
    clock = Clock()
    demo = DemoTransport(ecus, clock)
    return Vehicle(ReadOnlyLink(demo), ecus), demo, clock


@pytest.mark.parametrize("address, command", [
    ("7A", "14FF00"), ("7A", "3B8100"), ("7A", "1181"), ("7A", "30D10002"), ("7A", "10C0"), ("7A", "2181 "),
    ("26", "17FF00"), ("26", "14FF01"), ("99", "2181"), ("7A", ""), ("7A", "21A93B81"),
])
def test_unapproved_requests_never_reach_the_car(address, command):
    transport = FakeTransport()
    with pytest.raises(RequestBlocked):
        ReadOnlyLink(transport).request(address, command)
    assert transport.sent == []


def test_only_read_services_are_approved():
    assert {command[:2] for commands in ALLOWED_REQUESTS.values() for command in commands} == {"17", "21"}


def test_everything_the_dashboard_sends_is_approved():
    for signal in SIGNALS + EGR_SIGNALS:
        assert signal["request"] in ALLOWED_REQUESTS["7A"]
    for signal in WHEEL_SIGNALS:
        assert signal["request"] in ALLOWED_REQUESTS["01"]
    for system in SYSTEMS:
        assert system["faults"] in ALLOWED_REQUESTS[system["address"]]


@pytest.mark.parametrize("reply", ["", "NO DATA", "7F2112", "61AA00", "57A900"])
def test_bad_replies_are_errors(reply):
    with pytest.raises(EcuError):
        ReadOnlyLink(FakeTransport(reply)).request("7A", "21A9")


def test_simulated_values_survive_the_real_decoder(car):
    vehicle, demo, clock = car
    for name in SCENARIOS:
        demo.set_scenario(name)
        for step in range(130):
            clock.now += 1
            truth = demo.signals(clock.now - demo.started)
            for read, signals in ((vehicle.read_live, SIGNALS), (vehicle.read_egr, EGR_SIGNALS),
                                  (vehicle.read_wheels, WHEEL_SIGNALS)):
                live = read()
                assert live["errors"] == []
                for signal in signals:
                    expected = truth[signal["source"]] * signal["factor"]
                    # Volts have two decimals; everything else is good to half a unit
                    exact = {"egr_position": 0.01, "egr_position_target": 0.01, "egr_zero": 0.01, "pedal": 0.01,
                             "pedal_1": 0.01, "pedal_2": 0.01, "rail": 0.06, "rail_target": 0.06}
                    exact.update({s["key"]: 0.01 for s in WHEEL_SIGNALS})
                    tolerance = exact.get(signal["key"], 0.51 * signal["factor"])
                    assert live["values"][signal["key"]] == pytest.approx(expected, abs=tolerance), (name, signal["key"])


def test_known_frame(ecus):
    """Fixed bytes, so that a mistake shared by the encoder and decoder would show."""
    frame = bytearray(26)
    frame[0:4] = bytes.fromhex("61A90E1A")          # 3610 * 0.1 - 273 = 88 °C
    frame[10:12] = (1500).to_bytes(2, "big")        # 1500 hPa
    frame[12:14] = (300).to_bytes(2, "big")         # 300 * 100 hPa = 30 bar
    frame[18:20] = (700).to_bytes(2, "big")         # 700 * 20.4 mV = 14.28 V

    class Car:
        def request(self, address, command):
            return frame.hex() if command == "21A9" else ""

    live = Vehicle(ReadOnlyLink(Car()), ecus).read_live()
    assert live["values"]["coolant"] == 88
    assert live["values"]["boost"] == 1.5
    assert live["values"]["rail"] == 30
    assert live["values"]["battery"] == 14.28
    assert live["values"]["rpm"] is None
    assert len(live["errors"]) == 5


def test_health_check(car):
    vehicle, demo, _ = car
    healthy = vehicle.health_check()
    assert healthy["vin"] == DEMO_VIN
    assert all(s["faults"] == [] and s["error"] is None for s in healthy["systems"])

    demo.set_scenario("charging")
    found = {s["name"]: s["faults"] for s in vehicle.health_check()["systems"]}
    assert [(f["name"], f["present"]) for f in found["Двигател"]] == [("Напрежение на акумулатора", True)]
    assert [(f["name"], f["code"], f["present"]) for f in found["ABS / ESP"]] == [("Ниско захранващо напрежение", "50C0", False)]
    assert [f["name"] for f in found["Еърбег"]] == ["Захранване на управляващия блок на еърбега"]
    assert [(f["name"], f["present"]) for f in found["Бордови компютър (UCH)"]] == [("Стоп светлина, лява", True)]


@pytest.mark.parametrize("reply", ["57", "57021815E0"])
def test_a_cut_off_fault_list_is_not_reported_as_complete(ecus, reply):
    result = Vehicle(ReadOnlyLink(FakeTransport(reply)), ecus).health_check()
    engine = result["systems"][0]
    assert engine["error"] == "Непълен списък с грешки"


def test_every_fault_has_a_bulgarian_name(ecus):
    for system in SYSTEMS:
        ecu = ecus[system["address"]]
        if system["faults"] == "17FF00":
            names = ecu.values["FirstDTC"].lists.values()
        else:
            items = ecu.find(system["faults"]).positions
            names = [n.strip() for n in items if ecu.values[n].bitscount == 1 and "faut" in n]
        assert [n for n in names if fault_name(n) == n] == []


def test_logs_saved_in_english_are_shown_in_bulgarian():
    fault = {"name": "Battery voltage", "original": "Tension batterie", "code": "182A", "present": True}
    health = {"systems": [{"name": "Engine", "address": "7A", "faults": [fault], "error": None}]}
    relabel(health)
    relabel(None)
    assert health["systems"][0]["name"] == "Двигател" and fault["name"] == "Напрежение на акумулатора"


def test_warnings(car):
    vehicle, demo, clock = car
    seen = {}
    for name in SCENARIOS:
        demo.set_scenario(name)
        seen[name] = set()
        for _ in range(120):
            clock.now += 1
            seen[name] |= {w["signal"] for w in vehicle.read_live()["warnings"]}
    assert seen == {"healthy": set(), "cold": set(), "injector": set(), "egr": set(), "wheel": set(), "comfort": set(),
                    "boost": {"boost"}, "charging": {"battery"}}


def test_warnings_of_the_other_pages(car):
    vehicle, demo, clock = car
    seen = {}
    for name in SCENARIOS:
        demo.set_scenario(name)
        seen[name] = set()
        for _ in range(120):
            clock.now += 1
            for read in (vehicle.read_egr, vehicle.read_wheels):
                seen[name] |= {w["signal"] for w in read()["warnings"]}
    assert {name for name in seen if seen[name]} == {"egr", "wheel"}
    assert seen["egr"] == {"egr_position"} and seen["wheel"] == {"wheel_rl"}


class Replies:
    """A car that gives fixed answers."""

    def __init__(self, **replies):
        self.replies = replies

    def request(self, address, command):
        return self.replies.get("x" + command, "")


def test_known_history_frame(ecus):
    frame = bytearray(41)
    frame[0:3] = bytes.fromhex("61A001")
    frame[3:5] = (300).to_bytes(2, "big")
    frame[5:7] = (1234).to_bytes(2, "big")
    frame[7:9] = (6164).to_bytes(2, "big")
    frame[11], frame[12] = 7, 80                    # seen 7 times, 80 * 25 = 2000 rpm
    frame[21] = 0x20                                # third bit from the left: present
    frame[22:24] = (512).to_bytes(2, "big")
    injectors = bytes.fromhex("61DAFF") + b"ABC123" + bytes(6) + b"ZZZ999" + b"000000"
    car = Replies(x21A0=frame.hex(), x21DAFF=injectors.hex(), x21DA00="61DA04")
    result = Vehicle(ReadOnlyLink(car), ecus).read_history()
    mileage = result["mileage"]
    assert (mileage["count"], mileage["mil_km"], mileage["service_km"]) == (1, 300, 1234)
    assert [(f["name"], f["code"], f["km"], f["times"], f["rpm"], f["present"]) for f in mileage["faults"]] == [
        ("EGR клапан", "1814", 512, 7, 2000, True)]
    assert result["injectors"]["codes"] == ["ABC123", "00 00 00 00 00 00", "ZZZ999", "000000"]
    assert result["injectors"]["status"] == "Не са въведени"


def test_history_that_cannot_be_read_is_an_error(ecus):
    result = Vehicle(ReadOnlyLink(Replies(x21A0="61A001", x21DAFF="61DAFF4142")), ecus).read_history()
    assert result["mileage"] == {"error": "Непълен отговор"} and result["injectors"] == {"error": "Непълен отговор"}


def test_injector_code_that_is_not_text_is_shown_as_bytes():
    assert injector_code(b"A1B2C3") == "A1B2C3"
    assert injector_code(b"A1B2C\x00") == "41 31 42 32 43 00"


def test_egr_page_reports_a_bad_circuit_and_missing_frames(ecus):
    frame = bytearray(26)
    frame[0:2] = bytes.fromhex("61AC")
    frame[19] = 0b00001000                          # bits 4 and 5: open circuit
    live = Vehicle(ReadOnlyLink(Replies(x21AC=frame.hex())), ecus).read_egr()
    assert live["values"]["egr_circuit"] == "Прекъсната" and live["values"]["pedal"] is None
    assert [w["signal"] for w in live["warnings"]] == ["egr_circuit"] and len(live["errors"]) == 3


def drive(vehicle, demo, clock, store, scenario, seconds=300):
    """A log of the demo drive, without waiting for it."""
    demo.set_scenario(scenario)
    log_id = store.create(mode="demo", scenario=scenario, planned=seconds, health=vehicle.health_check())
    for t in range(seconds):
        store.append(log_id, {"type": "sample", "t": t, "values": vehicle.read_live()["values"]})
        clock.now += 1
    store.append(log_id, {"type": "end", "reason": "finished", "health": vehicle.health_check()})
    return store.load(log_id)


@pytest.mark.parametrize("scenario, expected", [
    ("healthy", set()), ("cold", set()), ("boost", {"Налягане на турбото", "Кодове за грешки"}),
    ("charging", {"Зареждане", "Кодове за грешки"}), ("injector", {"Баланс на цилиндрите", "Кодове за грешки"}),
])
def test_analysis_finds_each_simulated_problem(car, tmp_path, scenario, expected):
    log = drive(*car, LogStore(tmp_path), scenario)
    checks = analyse(log)["checks"]
    assert {c["name"] for c in checks if c["status"] == "attention"} == expected
    if scenario == "boost":
        assert next(c for c in checks if c["name"] == "Налягане на турбото")["spans"]
    if scenario == "injector":
        assert "цилиндър 3" in next(c for c in checks if c["name"] == "Баланс на цилиндрите")["detail"]


def empty_log(samples):
    return {"samples": samples, "health_start": None, "health_end": None}


def test_analysis_does_not_call_missing_data_healthy():
    nothing = {s["key"]: None for s in SIGNALS}
    for samples in ([], [{"t": t, "values": nothing} for t in range(60)]):
        checks = analyse(empty_log(samples))["checks"]
        assert "ok" not in {c["status"] for c in checks}


def test_unreadable_systems_are_not_reported_as_fault_free():
    def health(error):
        return {"systems": [{"name": "Engine", "faults": [], "error": error}]}

    def status(error):
        checks = analyse({"samples": [], "health_start": None, "health_end": health(error)})["checks"]
        return next(c["status"] for c in checks if c["name"] == "Кодове за грешки")

    assert status("No reply") == "unknown"
    assert status(None) == "ok"


def test_fault_that_appears_while_recording():
    fault = {"name": "Misfire", "original": "Rate", "code": "183B", "present": True}

    def health(faults):
        return {"systems": [{"name": "Engine", "faults": faults, "error": None}]}

    log = {"samples": [], "health_start": health([]), "health_end": health([fault])}
    detail = next(c["detail"] for c in analyse(log)["checks"] if c["name"] == "Кодове за грешки")
    assert "Появили се по време на записа: 1" in detail


def test_stretches_end_at_gaps():
    samples = [{"t": t, "values": {"rpm": 1}} for t in (0, 1, 2, 10, 11, 20)]
    assert stretches(samples, ("rpm",), lambda v: True, 1) == [[0, 2], [10, 11]]


def test_logs_survive_interruption(tmp_path):
    store = LogStore(tmp_path / "logs")
    assert list(store.all()) == []
    log_id = store.create(mode="demo", scenario="healthy", planned=60, health=None)
    store.append(log_id, {"type": "sample", "t": 0, "values": {"boost": 1.0}})
    with open(tmp_path / "logs" / (log_id + ".jsonl"), "a") as out:
        out.write('{"type": "sam')
    (tmp_path / "logs" / "20200101-000000-000000.jsonl").write_text("{broken")
    logs = list(store.all())
    assert [(log["id"], log["reason"], len(log["samples"])) for log in logs] == [(log_id, "interrupted", 1)]
    for bad in ("../secret", "..", "20200101"):
        with pytest.raises(KeyError):
            store.load(bad)


class FakeVehicle:
    fail_after = None

    def __init__(self):
        self.reads = 0

    def health_check(self):
        return {"systems": []}

    read_egr = read_wheels = read_history = read_faults = health_check

    def read_live(self):
        self.reads += 1
        if self.fail_after and self.reads > self.fail_after:
            raise OSError("adapter unplugged")
        return {"values": {"rpm": 800}, "warnings": [], "errors": []}


def finish(recorder):
    deadline = time.monotonic() + 5
    while recorder.active and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not recorder.active


def test_recording(tmp_path):
    store = LogStore(tmp_path)
    recorder = Recorder(store, interval=0.02)
    recorder.start(FakeVehicle(), 0.2, "demo", "healthy")
    with pytest.raises(Busy):
        recorder.start(FakeVehicle(), 1, "demo", "healthy")
    finish(recorder)
    log = store.load(recorder.last["id"])
    assert recorder.last["reason"] == "finished" and recorder.last["elapsed"] == recorder.last["planned"] == 0.2
    assert log["reason"] == "finished" and 5 <= len(log["samples"]) <= 11 and log["health_end"] is not None

    recorder.start(FakeVehicle(), 60, "demo", "healthy")
    recorder.stop(wait=True)
    assert store.load(recorder.last["id"])["reason"] == recorder.last["reason"] == "stopped"


def test_a_failed_recording_is_reported_and_kept(tmp_path):
    vehicle = FakeVehicle()
    vehicle.fail_after = 3
    recorder = Recorder(LogStore(tmp_path), interval=0.01)
    recorder.start(vehicle, 5, "demo", "healthy")
    finish(recorder)
    assert "adapter unplugged" in recorder.last["error"] and recorder.last["reason"] == "error"
    assert len(LogStore(tmp_path).load(recorder.last["id"])["samples"]) == 3


@pytest.fixture
def server(tmp_path):
    connection = Connection({}, Library(), DemoTransport({}), Settings(tmp_path / "settings.json"), tmp_path / "log")
    connection.disconnect("demo")
    connection._vehicle = FakeVehicle()
    running = WebServer(0, connection, LogStore(tmp_path))
    threading.Thread(target=running.serve_forever, daemon=True).start()
    yield running
    running.shutdown()
    running.server_close()


def call(server, method, path, body=None, **headers):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    connection.request(method, path, body, headers)
    response = connection.getresponse()
    content = response.read()
    connection.close()
    return response.status, content


def test_server(server):
    assert server.server_address[0] == "127.0.0.1"
    for path in ("/", "/app.js", "/language.js", "/english.js", "/style.css", "/logo.svg", "/api/info",
                 "/api/logs", "/api/status", "/api/live", "/api/faults", "/api/egr", "/api/wheels", "/api/history"):
        assert call(server, "GET", path)[0] == 200
    for path in ("/../server.py", "/api/logs/../../x", "/nope"):
        assert call(server, "GET", path)[0] == 404
    json_type = {"Content-Type": "application/json"}
    assert call(server, "POST", "/api/scenario", json.dumps({"scenario": "cold"}), **json_type)[0] == 200
    assert server.connection.demo.scenario == "cold"
    for body in ("{", "[]", "{}", '{"scenario": "nope"}'):
        assert call(server, "POST", "/api/scenario", body, **json_type)[0] == 400


def test_recording_through_the_server(server):
    json_type = {"Content-Type": "application/json"}
    for bad in (0, -5, 7201, "60", True, None):
        assert call(server, "POST", "/api/record", json.dumps({"seconds": bad}), **json_type)[0] == 400
    assert call(server, "POST", "/api/record", '{"seconds": 60}', **json_type)[0] == 201
    assert call(server, "POST", "/api/record", '{"seconds": 60}', **json_type)[0] == 409
    assert call(server, "POST", "/api/scenario", '{"scenario": "cold"}', **json_type)[0] == 409
    for path in ("/api/egr", "/api/wheels", "/api/history", "/api/faults"):
        assert call(server, "GET", path)[0] == 409
    for path in ("/api/connect", "/api/disconnect", "/api/demo"):
        assert call(server, "POST", path, '{"address": "COM1"}', **json_type)[0] == 409
    assert call(server, "POST", "/api/stop", "{}", **json_type)[0] == 200
    finish(server.recorder)
    logs = json.loads(call(server, "GET", "/api/logs")[1])
    assert len(logs) == 1 and logs[0]["reason"] == "stopped"
    assert call(server, "GET", "/api/logs/" + logs[0]["id"])[0] == 200


def test_other_websites_are_refused(server):
    assert call(server, "GET", "/api/info", Host="evil.example")[0] == 403
    assert call(server, "GET", "/api/info", Origin="http://evil.example")[0] == 403
    assert call(server, "POST", "/api/scenario", '{"scenario": "cold"}', **{"Content-Type": "text/plain"})[0] == 403
    assert server.connection.demo.scenario == "healthy"
