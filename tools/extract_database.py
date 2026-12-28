"""Make the small Vel Satis database from the full DDT4All one.

    python tools/extract_database.py ecu.zip velsatis.zip

The content comes from Renault's DDT2000: keep both files on your own computer.
"""
import json
import sys
import zipfile

PROJECT = "X73"


def extract(source, target):
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as new:
        index = {name: entry for name, entry in json.loads(old.read("db.json")).items()
                 if PROJECT in (p.upper() for p in entry["projects"])}
        for name in sorted(index):
            new.writestr(name, old.read(name))
        new.writestr("db.json", json.dumps(index, indent=1, sort_keys=True))
    return len(index)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    count = extract(*sys.argv[1:])
    print(f"{count} control unit files written to {sys.argv[2]}")
