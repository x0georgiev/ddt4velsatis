<p align="center"><img src="ddt4velsatis/web/static/car.svg" width="420" alt="Cartoon of a Renault Vel Satis from the front"></p>

# ddt4velsatis

Diagnostics for one car: a Renault Vel Satis (X73), 2003, 2.2 dCi, 150 PS. It opens in the browser, in
English or Bulgarian: choose the language at the top right.

**Based on [DDT4All](https://github.com/cedricp/ddt4all) by Cedric Paille and contributors.** See
[Credits](#credits).

It shows live data, EGR and pedal values, wheel speeds, fault codes, mileage with faults and injector codes,
and makes timed recordings with an automatic analysis. The page **Control units** (Блокове) checks which of 13 control units
are in the car and shows everything each one reports.

> **Not yet tried on a real car.** The connection has been tested only with a simulated adapter. The demo
> needs no car: choose **Explore with demo data** in the first step.

## Start

You need Python 3.8 or later and the database file `velsatis.zip` in this folder.

**Windows:** install [Python](https://www.python.org/downloads/) with "Add python.exe to PATH" ticked, then
double-click `start.bat`. The first start needs the internet for about a minute, later ones do not. Keep the black
window open while you use the app. To move the app to another computer, copy this folder without `ecu.zip`, `ecus/`
and `environment/`.

**Mac or Linux:** `python3 start.py` does the same. Or install it yourself:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -e .
ddt4velsatis
```

It opens `http://127.0.0.1:8765/`, which only your own computer can reach. Recordings are kept in `recordings/`.

### Connect to the car

You need an ELM327-type adapter that supports the K-line (KWP2000): USB, classic Bluetooth paired in the system
settings, or WiFi. Simple "KKL" or BMW "K+DCAN" cables are not ELM327 adapters and do not work. 
The app opens with three steps: prepare, choose the adapter, connect. Each check is shown, and when one fails, the page
says what to do. The menu appears once the car is connected. The light at the top is green while it is, and red
otherwise.

Everything exchanged with the adapter is written to `logs/`. Those files contain the VIN of the car: look through them
before sharing.

### The database

`velsatis.zip` holds the 40 control unit files for this car. It is not in git, because its content comes from
Renault's DDT2000. Make it once from the full DDT4All database:

```bash
python tools/extract_database.py ecu.zip velsatis.zip
```

## Safety

The app only reads. Every request must be on the exact list in `ddt4velsatis/link/readonly.py`; anything else is
refused before it reaches the car. The after-sales code and the immobiliser data are deliberately not on it.

Use it at your own risk. On a test drive, let a passenger operate the laptop.

## Development

```bash
pip install -e ".[dev]"
pytest
```

`tests/golden/` holds recordings of how the original DDT4All code decodes values and talks to an adapter. The new code
is tested against them.

English is the default language, but the texts in the code are Bulgarian. `web/static/english.js` holds the English for every text, and `tests/test_language.py`
fails when one is missing.

## Credits

This is a modified version of DDT4All 3.1.9, changed since December 2026. It is not the official DDT4All: please
do not report its problems to the DDT4All authors.

- **Author of DDT4All:** Cedric Paille
- **Contributors:** Furtif, jyte, bovirus, not-jan, joeyave, josefe17, shrlnm, jneuhauser, gobo-ws, Dante383,
  jan-stanek, mrechte, frederic34, memleketim05, landswellsong, krzeminskim, Jodaille, TA1GI, walkman2021
  and everyone else in the git history

The original program supports many more cars and adapters: <https://github.com/cedricp/ddt4all>.

## Licence

GPL-3.0-or-later, the same as DDT4All. See [LICENSE](LICENSE).
