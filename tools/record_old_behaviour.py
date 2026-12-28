"""Record how the original DDT4All code behaves, to compare the new code with. Needs the original code.

    PYTHONPATH=src python tools/record_old_behaviour.py velsatis.zip
"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "ddt4velsatis"))

import ddt4all.options as options  # noqa: E402
from ddt4all.core.ecu.ecu_file import EcuFile  # noqa: E402
from ddt4all.core.elm import elm as old  # noqa: E402
from decoder_cases import fingerprint  # noqa: E402
from fake_adapter import FakeAdapter  # noqa: E402

GOLDEN = ROOT / "tests" / "golden"
ENGINE = {"21A9": "61 A9 01 02 03 04", "17FF00": "57 00", "21AA": "7F 21 22"}
ABS = {"17FF00": "57 01 50 35 41"}
ERROR = "BUS INIT: ...ERROR"
SCENARIOS = {
    "healthy": {},
    "first_fast_init_fails": {"fast": [ERROR], "slow": [ERROR]},
    "only_slow_init_works": {"fast": [ERROR], "slow": ["BUS INIT: OK"]},
    "control_unit_silent": {"fast": [ERROR, ERROR], "slow": [ERROR]},
}


def decoder(database):
    result = {}
    with zipfile.ZipFile(database) as archive, tempfile.TemporaryDirectory() as folder:
        for name in sorted(json.loads(archive.read("db.json"))):
            definition = json.loads(archive.read(name))
            path = Path(folder) / "ecu.json"
            path.write_text(json.dumps(definition), encoding="ascii")
            ecu = EcuFile(str(path), True)

            def decode(request, value, reply):
                item, data = ecu.requests[request].dataitems[value], ecu.data[value]
                return (data.getDisplayValue(reply, item, ecu.endianness),
                        data.getHexValue(reply, item, ecu.endianness))

            result[name] = fingerprint(name, definition, decode)
    return result


def kline():
    result = {}
    options.simulation_mode, options.log, options.opt_si = False, "", False
    with tempfile.TemporaryDirectory() as folder, \
            mock.patch.object(options, "save_config"), mock.patch.object(old, "get_logs_dir", lambda: folder):
        for name, script in SCENARIOS.items():
            adapter = FakeAdapter({"7A": ENGINE, "01": ABS}, **script)
            with mock.patch("serial.Serial", lambda **settings: adapter):
                link = old.ELM("COM1", 38400, "STD_USB")
            steps = {"connect": list(adapter.sent)}

            def run(step, action):
                adapter.sent.clear()
                answer = action()
                steps[step] = {"sent": list(adapter.sent), "result": answer}
                return answer

            def select(address):
                link.init_iso()
                return link.set_iso_addr(address, {"ecuname": "x", "protocol": "KWP2000"})

            if run("select 7A", lambda: select("7A")):
                run("session", lambda: link.start_session_iso("10C0"))
                for request in ENGINE:
                    run("request " + request, lambda: link.request(request, cache=False).strip())
                run("select 01", lambda: select("01"))
                run("request ABS", lambda: link.request("17FF00", cache=False).strip())
            link.port = None
            result[name] = steps
    return result


if __name__ == "__main__":
    for file, content in (("decoder", decoder(sys.argv[1])), ("kline", kline())):
        path = GOLDEN / (file + ".json")
        path.write_text(json.dumps(content, indent=1, sort_keys=file == "decoder") + "\n", encoding="utf-8")
        print(path)
