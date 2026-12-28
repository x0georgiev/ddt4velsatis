# ddt4velsatis

Diagnostics for one car: a Renault Vel Satis (X73), 2003, 2.2 dCi, 150 PS. The interface is in Bulgarian
and opens in the browser.

**Based on [DDT4All](https://github.com/cedricp/ddt4all) by Cedric Paille and contributors.** See
[Credits](#credits).

It shows live data, EGR and pedal values, wheel speeds, fault codes, mileage with faults and injector codes,
and makes timed recordings with an automatic analysis.

> **Demo only for now.** The app runs on a simulated car. The connection to the real one is the next step:
> see [docs/SPEC.md](docs/SPEC.md).

## Start

You need Python 3.8 or later and the database file `velsatis.zip` in this folder.

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -e .
ddt4velsatis
```

It opens `http://127.0.0.1:8765/`, which only your own computer can reach. Recordings are kept in `recordings/`.

### The database

`velsatis.zip` holds the 40 control unit files for this car. It is not in git, because its content comes from
Renault's DDT2000. Make it once from the full DDT4All database:

```bash
python tools/extract_database.py ecu.zip velsatis.zip
```

## Safety

The app only reads. Every request must be on the exact list in `src/ddt4velsatis/link/readonly.py`; anything else is
refused before it reaches the car.

Use it at your own risk. On a test drive, let a passenger operate the laptop.

## Development

```bash
pip install -e ".[dev]"
pytest
```

`tests/golden/` holds recordings of how the original DDT4All code decodes values and talks to an adapter. The new code
is tested against them.

## Credits

This is a modified version of DDT4All 3.1.9, changed since December 2026. It is not the official DDT4All: please
do not report its problems to the DDT4All authors.

- **Author of DDT4All:** Cedric Paille
- **Contributors:** Furtif, jyte, bovirus, not-jan, joeyave, josefe17, shrlnm, jneuhauser, gobo-ws, Dante383,
  jan-stanek, mrechte, frederic34, memleketim05, landswellsong, krzeminskim, Jodaille, TA1GI, walkman2021
  and everyone else in the git history

The original program supports many more cars and adapters: <https://github.com/cedricp/ddt4all>.

## Licence

GPL-3.0-or-later, the same as DDT4All. See [license.txt](license.txt).
