# The tests replace parts of the app with stand-ins, which a type checker cannot follow
# pyright: reportAttributeAccessIssue=false, reportOptionalSubscript=false, reportOptionalMemberAccess=false
# pyright: reportCallIssue=false, reportArgumentType=false, reportOperatorIssue=false, reportIncompatibleMethodOverride=false
"""The other control units: which are in the car, their faults, and everything they report."""
import json
import re
import threading

import pytest
from test_app import call
from test_connection import DATABASE

from ddt4velsatis.car.definitions import Library, load_definitions
from ddt4velsatis.car.labels import BULGARIAN, FLAG_FAULTS
from ddt4velsatis.car.value_labels import FRAMES, VALUES
from ddt4velsatis.car.vehicle import (
    BY_ADDRESS,
    DEFINITION_FILES,
    OTHER_FILES,
    SYSTEMS,
    Vehicle,
)
from ddt4velsatis.link.connection import Connection
from ddt4velsatis.link.demo import FLAGS, IDENTITIES, SCENARIOS, DemoTransport
from ddt4velsatis.link.readonly import (
    ALLOWED_REQUESTS,
    EcuError,
    NoAnswer,
    ReadOnlyLink,
)
from ddt4velsatis.recording.logs import LogStore
from ddt4velsatis.settings import Settings
from ddt4velsatis.web.server import WebServer

pytestmark = pytest.mark.skipif(not DATABASE.exists(), reason="velsatis.zip is not installed")
CYRILLIC = re.compile("[а-яА-Я]")


@pytest.fixture(scope="module")
def library():
    return Library(DATABASE)


@pytest.fixture(scope="module")
def ecus():
    return load_definitions(DATABASE, DEFINITION_FILES)


@pytest.fixture
def car(ecus, library):
    demo = DemoTransport(ecus)
    return demo, Vehicle(ReadOnlyLink(demo), ecus, library)


def files(address):
    return {BY_ADDRESS[address]["file"], *OTHER_FILES.get(address, ())}


def raw_requests(name):
    import zipfile
    with zipfile.ZipFile(DATABASE) as archive:
        return json.loads(archive.read(name))["requests"]


def test_only_plain_reads_are_allowed():
    """Each allowed request is a read in the database, for this control unit, that needs no parameter."""
    assert set(ALLOWED_REQUESTS) == set(BY_ADDRESS)
    for address, allowed in ALLOWED_REQUESTS.items():
        described = {}
        for name in files(address):
            for request in raw_requests(name):
                described.setdefault(request.get("sentbytes"), []).append(request)
        for command in allowed:
            assert command == "17FF00" or re.fullmatch("21[0-9A-F]{2}|21DA(00|FF)", command), (address, command)
            assert command in described, (address, command)
            if command not in ("21A0", "17FF00"):  # their parameters are the fault number and FF00, all faults
                assert any(not r.get("sendbyte_dataitems") for r in described[command]), (address, command)


def test_immobiliser_and_after_sales_codes_are_never_read():
    assert not ALLOWED_REQUESTS["26"] & {"21A2", "21DC", "21F2"}


def test_the_scan_finds_the_units_of_the_car(car):
    _, vehicle = car
    units = [vehicle.read_unit(s["address"]) for s in SYSTEMS]
    assert {u["address"] for u in units if u["present"]} == set(IDENTITIES)
    assert all(u["known"] and u["version"] for u in units if u["present"])
    assert all(u["faults"] == [] and u["error"] is None for u in units)


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_faults_of_the_other_units(car, scenario):
    demo, vehicle = car
    demo.set_scenario(scenario)
    faults = {s["address"]: s["faults"] for s in vehicle.read_faults()["systems"]}
    assert len(faults) == 8
    if scenario != "comfort":
        assert not any(faults[a] for a in ("29", "51", "08", "0D"))
        return
    shown = {a: [(f["name"], f["present"]) for f in found] for a, found in faults.items() if found}
    assert shown == {
        "29": [("Сензор за температура на изпарителя, прекъсната верига", True), ("Недостатъчно фреон", False)],
        "51": [("Датчик за ниво на горивото, прекъсната верига", False)],
        "08": [("Няма сигнал от сензора в гумата, задно ляво", True)],
        "0D": [("Ръчка, контакт за освобождаване", False)],
    }


def test_every_fault_bit_is_found_and_has_the_right_state(ecus):
    """Set one bit at a time in the real layout."""
    for address, names in FLAG_FAULTS.items():
        command = BY_ADDRESS[address]["faults"]
        request = ecus[address].find(command)
        assert set(names) <= set(request.positions), address
        for name in names:
            class OneBit(DemoTransport):
                def request(self, unit, wanted):
                    FLAGS["test", address, command] = (name,)  # noqa: B023 - used within this round
                    self.scenario = "test"
                    return super().request(unit, wanted)
            try:
                found = Vehicle(ReadOnlyLink(OneBit(ecus)), ecus)._read_faults(BY_ADDRESS[address], ecus[address])
            finally:
                FLAGS.pop(("test", address, command), None)
            assert [(f["original"], f["present"]) for f in found["faults"]] == [(name, "émo" not in name and "memo" not in name)]


def test_no_fault_bit_was_forgotten(ecus):
    climate = {n for n, _ in ecus["29"].find("21C0").positions.items()}
    dashboard = {n for n, v in ecus["51"].values.items() if "panne" in " ".join(v.lists.values())}
    assert climate == set(FLAG_FAULTS["29"]) and dashboard == set(FLAG_FAULTS["51"])


def test_both_dashboards_store_their_faults_in_the_same_place(ecus, library):
    other = library.get("tdbX74_X73.json")
    first, second = ecus["51"].find("21C0"), other.find("21C0")
    assert first.positions == second.positions
    assert all(ecus["51"].values[n] == other.values[n] for n in first.positions)


def test_faults_and_values_have_bulgarian_names(ecus, library):
    for address in ("29", "51", "08", "0D", "6E", "07", "0E", "0B", "1A"):
        for name in files(address):
            definition = library.get(name)
            if "FirstDTC" in definition.values:
                missing = [t for t in definition.values["FirstDTC"].lists.values() if t not in BULGARIAN]
                assert missing == [], name
    for address, names in VALUES.items():
        known = {n for f in files(address) for n in library.get(f).values}
        assert set(names) <= known, (address, set(names) - known)
        assert all(CYRILLIC.search(text) for text in names.values())
    for address, frames in FRAMES.items():
        assert set(frames) <= ALLOWED_REQUESTS[address], address


@pytest.mark.parametrize("address", IDENTITIES)
def test_all_values(car, address):
    _, vehicle = car
    unit = vehicle.read_values(address)
    assert unit["known"] and [g for g in unit["groups"] if g["error"]] == []
    assert {g["command"] for g in unit["groups"]} <= ALLOWED_REQUESTS[address]
    for group in unit["groups"]:
        assert group["values"], group["command"]
        for value in group["values"]:
            assert value["value"] is None or value["value"].isprintable()
    json.dumps(unit)


def test_values_people_can_read(car):
    _, vehicle = car

    def values(address):
        return {(g["command"], v["original"]): (v["name"], v["value"], v["unit"])
                for g in vehicle.read_values(address)["groups"] for v in g["values"]}

    climate, tyres, dashboard = values("29"), values("08"), values("51")
    assert climate["21C1", "Température extérieure"] == ("Външна температура", "12", "°C")
    assert climate["21C2", "Moteur tournant"] == ("Двигателят работи", "Да", "")
    name, pressure, unit = tyres["21DA", "Pression roue1"]
    assert (name, unit) == ("Колело 1, налягане", "bar") and abs(float(pressure) - 2.3) < 0.02
    assert dashboard["21C0", "Contact capot moteur"] == ("Преден капак", "Затворен", "")


class Unit:
    """One control unit with fixed answers."""

    def __init__(self, **answers):
        self.answers = answers

    def request(self, address, command):
        return self.answers.get("x" + command, "")


def test_a_refusal_means_the_unit_is_there(ecus, library):
    unit = Vehicle(ReadOnlyLink(Unit(x2180="7F2112", x17FF00="5700")), ecus, library).read_unit("0E")
    assert (unit["present"], unit["known"], unit["version"], unit["faults"], unit["error"]) == (True, False, "", [], None)


def test_an_unknown_version_is_marked(ecus, library):
    strange = IDENTITIES["29"].replace(b"189".hex(), b"XYZ".hex())
    vehicle = Vehicle(ReadOnlyLink(Unit(x2180=strange, x21C0="61C0" + "00" * 24)), ecus, library)
    assert vehicle.read_unit("29")["known"] is False and "XYZ" in vehicle.read_unit("29")["version"]
    assert vehicle.read_values("29")["known"] is False


def test_the_right_version_of_two_is_used(ecus, library):
    old = IDENTITIES["07"] if "07" in IDENTITIES else "61800000000000" + "05" + b"267 ".hex() + "00000000" + "01010010" + "00" * 6
    transport = Unit(x2180=old, x21C1="61C1" + "00" * 30, x17FF00="5701900162")
    vehicle = Vehicle(ReadOnlyLink(transport), ecus, library)
    unit = vehicle.read_unit("07")
    assert unit["known"] and [(f["name"], f["present"]) for f in unit["faults"]] == [("Заден сензор за височина", True)]
    groups = {g["command"]: g for g in vehicle.read_values("07")["groups"]}
    assert "21C1" in groups and "21C0" not in groups and groups["21D2"]["error"]


def test_a_short_reply_gives_no_invented_values(ecus, library):
    vehicle = Vehicle(ReadOnlyLink(Unit(x2180=IDENTITIES["29"], x21C1="61C160")), ecus, library)
    group = next(g for g in vehicle.read_values("29")["groups"] if g["command"] == "21C1")
    assert [v["value"] for v in group["values"]] == ["13.8"] + [None] * 22
    with pytest.raises(EcuError):
        vehicle._fault_flags(BY_ADDRESS["29"], ecus["29"], "61C000")


def test_a_silent_unit(car):
    with pytest.raises(NoAnswer):
        car[1].read_values("6E")


def test_through_the_server(ecus, library, tmp_path):
    connection = Connection(ecus, library, DemoTransport(ecus), Settings(tmp_path / "s.json"), tmp_path / "log")
    connection.disconnect("demo")
    server = WebServer(0, connection, LogStore(tmp_path))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        listed = json.loads(call(server, "GET", "/api/info")[1])["units"]
        assert [u["address"] for u in listed] == [s["address"] for s in SYSTEMS]
        assert json.loads(call(server, "GET", "/api/units/29")[1])["present"] is True
        assert json.loads(call(server, "GET", "/api/units/6E")[1])["present"] is False
        assert json.loads(call(server, "GET", "/api/units/08/values")[1])["groups"]
        status, body = call(server, "GET", "/api/units/6E/values")
        assert status == 409 and "Няма отговор" in json.loads(body)["error"]
        for bad in ("/api/units/", "/api/units/99", "/api/units/29/14FF00", "/api/units/29/values/x", "/api/units"):
            assert call(server, "GET", bad)[0] == 404
        server.recorder._thread = threading.current_thread()
        assert server.recorder.active
        assert call(server, "GET", "/api/units/29")[0] == 409
    finally:
        server.recorder._thread = None
        server.shutdown()
        server.server_close()
