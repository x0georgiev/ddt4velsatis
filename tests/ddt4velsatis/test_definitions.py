"""The decoder must give exactly what the original DDT4All code gave (recorded in tests/golden)."""
import json
import zipfile
from pathlib import Path

import pytest

from ddt4velsatis.car.definitions import Definition
from .decoder_cases import fingerprint

ROOT = Path(__file__).resolve().parents[2]
DATABASE = ROOT / "velsatis.zip"
GOLDEN = json.loads((ROOT / "tests" / "golden" / "decoder.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_same_values_as_the_original(name):
    if not DATABASE.exists():
        pytest.skip("velsatis.zip is not installed")
    with zipfile.ZipFile(DATABASE) as archive:
        content = json.loads(archive.read(name))
    definition = Definition(content)

    def decode(request, value, reply):
        request = definition.requests[request]
        number = definition.raw(request, value, reply)
        digits = (definition.values[value].bitscount + 7) // 8 * 2
        return definition.text(request, value, reply), None if number is None else "%0*x" % (digits, number)

    assert fingerprint(name, content, decode) == GOLDEN[name]
