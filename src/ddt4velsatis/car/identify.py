"""Which control unit is this? The rules come from EcuScanner and EcuIdent of DDT4All, by Cedric Paille
and contributors (GPL-3.0-or-later)."""
from dataclasses import dataclass

from ddt4velsatis.link.readonly import EcuError


@dataclass(frozen=True)
class Identity:
    diagnostic: str
    supplier: str
    software: str
    version: str

    def __str__(self):
        return f"{self.supplier}, софтуер {self.software}, версия {self.version}, диагностика {self.diagnostic}"


def read_identity(reply):
    """Decode the reply to 2180."""
    data = bytes.fromhex(reply)
    if len(data) < 20:
        raise EcuError("Непълна идентификация")
    supplier = data[8:12].decode("ascii", errors="ignore").strip()
    return Identity(str(data[7]), supplier, data[16:18].hex().upper(), data[18:20].hex().upper())


def match(index, address, identity):
    """(definition file, exact?) or None. Without an exact match the nearest version of the same unit is taken."""
    near = []
    for name, entry in sorted(index.items()):
        if entry["address"].upper() != address:
            continue
        for known in entry["autoidents"]:
            same = (known["diagnostic_version"], known["supplier_code"].strip(), known["soft_version"].strip().upper())
            if same != (identity.diagnostic, identity.supplier, identity.software):
                continue
            version = known["version"].strip().upper()
            if version == identity.version:
                return name, True
            try:
                near.append((abs(int(version, 16) - int(identity.version, 16)), name))
            except ValueError:
                pass  # versions written as text cannot be compared
    return (min(near)[1], False) if near else None
