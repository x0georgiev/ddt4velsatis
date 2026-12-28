"""Control unit definitions: what each reply means.

The rules come from EcuFile, EcuRequest and EcuData of DDT4All, by Cedric Paille and contributors
(GPL-3.0-or-later). Rewritten in 2026 for reading JSON definitions only.
"""
import json
import zipfile
from dataclasses import dataclass, field, fields


@dataclass(frozen=True)
class Value:
    """How a number is stored and shown."""
    bitscount: int = 8
    bytescount: int = 1
    signed: bool = False
    bytesascii: bool = False
    scaled: bool = False
    step: float = 1.0
    offset: float = 0.0
    divideby: float = 1.0
    format: str = ""
    unit: str = ""
    lists: dict = field(default_factory=dict)  # number -> text


@dataclass(frozen=True)
class Position:
    """Where a value is in a reply. Bytes count from 1."""
    firstbyte: int = 0
    bitoffset: int = 0
    endian: str = ""


@dataclass(frozen=True)
class Request:
    name: str
    command: str
    minbytes: int
    positions: dict  # value name -> Position


def _build(kind, content):
    known = {f.name for f in fields(kind)}
    return kind(**{k: v for k, v in content.items() if k in known})


class Definition:
    def __init__(self, content):
        self.name = content.get("ecuname", "")
        self.endian = content.get("endian", "")
        self.values = {}
        for name, value in content["data"].items():
            lists = {int(number): text for number, text in value.get("lists", {}).items()}
            self.values[name] = _build(Value, {**value, "lists": lists})
        self.requests = {}
        for request in content["requests"]:
            positions = {name: _build(Position, position)
                         for name, position in request.get("receivebyte_dataitems", {}).items()}
            self.requests[request["name"]] = Request(request["name"], request.get("sentbytes", ""),
                                                     request.get("minbytes", 0), positions)

    def find(self, command):
        """The request that decodes the reply to these bytes; several can share them."""
        matches = [r for r in self.requests.values() if r.command == command and r.positions]
        for request in matches:
            if request.name == "ReadDTC":
                return request
        if not matches:
            raise KeyError(f"No definition for {command} in {self.name}")
        return matches[0]

    def raw(self, request, name, reply):
        """The stored number without any conversion, or None if the reply (hex text) is too short."""
        value, position = self.values[name], request.positions[name]
        data = bytes.fromhex(reply)
        start = position.firstbyte - 1
        size = (value.bitscount + position.bitoffset + 7) // 8
        if start < 0 or start + size > len(data):
            return None
        number = int.from_bytes(data[start:start + size], "big")
        mask = (1 << value.bitscount) - 1
        if (position.endian or self.endian) == "Little":
            number = number >> position.bitoffset & mask
            return int.from_bytes(number.to_bytes((value.bitscount + 7) // 8, "big"), "little")
        return number >> size * 8 - position.bitoffset - value.bitscount & mask

    def text(self, request, name, reply):
        """The value as shown to people: a name from a list, a scaled number, or hex."""
        number = self.raw(request, name, reply)
        if number is None:
            return None
        value = self.values[name]
        digits = (value.bitscount + 7) // 8 * 2
        plain = f"{number:0{digits}x}"
        if value.bytesascii:
            return bytes.fromhex(plain).decode("utf-8", errors="ignore")
        if value.signed and value.bytescount in (1, 2):
            sign = 1 << value.bytescount * 8 - 1
            number = (number & sign - 1) - (number & sign)
        if not value.scaled:
            return value.lists.get(number, plain)
        if value.divideby == 0:
            return None
        result = (number * float(value.step) + float(value.offset)) / float(value.divideby)
        if "." in value.format:
            decimals = len(value.format.split(".")[1])
            return f"{result:.{decimals}f}"
        return str(int(result)) if int(result) == result else str(result)


class Library:
    """Every definition in the database, loaded when first needed."""

    def __init__(self, database=None):
        self._database = database
        self.index = load_index(database) if database else {}
        self._loaded = {}

    def get(self, name):
        if name not in self._loaded:
            self._loaded[name] = load_definitions(self._database, {name: name})[name]
        return self._loaded[name]


def load_index(database):
    """The list of control units in the database, with the versions each file is for."""
    with zipfile.ZipFile(database) as archive:
        return json.loads(archive.read("db.json"))


def load_definitions(database, files):
    """Read the named definition files from velsatis.zip (or the full ecu.zip): {key: Definition}."""
    with zipfile.ZipFile(database) as archive:
        return {key: Definition(json.loads(archive.read(name))) for key, name in files.items()}
