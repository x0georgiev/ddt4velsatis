# ddt4velsatis: specification

Status: approved 28 December 2026. Steps 0 to 4 are done. Without the car, step 7 and most of step 8 are also built: the control units page, the all-values view and the Windows start file. Steps 5 and 6, and confirming step 7, need the car and an adapter. Fault clearing waits for them.

## 1. Goal

Turn this copy of DDT4All into **ddt4velsatis**: a small diagnostics app for one car, a Renault Vel Satis (X73), 2003, 2.2 dCi, 150 PS.

- One interface: the web pages we already started, in Bulgarian, with an English
  translation chosen at the top right. The old PyQt interface goes.
- It connects to the real car through an ELM327-type adapter. Demo mode stays.
- It contains only code, packages and data that this car needs.
- DDT4All and its authors stay clearly credited, and the licence stays GPL-3.0-or-later.

**Not goals:** other cars, programming or configuring control units, editing the ECU database, a phone app.

## 2. What we found

### The car needs very little of DDT4All

The database has 40 definition files for the X73. Every control unit we read, and nearly all the others, use the same protocol: **KWP2000 over the K-line, fast init**. CAN appears only in files for the radio, hands-free kit, one parking-sensor variant, one petrol engine and the raw CAN bus descriptions.

So one protocol is enough. CAN, DoIP, J2534 and USB-CAN support can all go.

### Size today

| Part | Python lines | Needed? |
|---|---:|---|
| `ui/` (old PyQt interface) | 8,167 | No |
| `plugins/` (Clio, Megane, Laguna, Zoe, card programming) | 4,347 | No |
| `generated/` (icons and translations) | about 34,000 | No |
| `core/elm` (adapters) | 2,878 | About 10%: serial port, K-line start, errors |
| `core/ecu` (definitions and decoding) | 2,203 | About a third: load, decode, identify |
| `core/j2534`, `doip`, `usbdevice`, `parameters` | 2,064 | No |
| `cli/` | 156 | No |
| `dashboard/` (ours) | 1,327 | Yes, plus 709 lines of HTML, CSS and JS |

The percentages are estimates.

### Packages

| Package | Used by (in DDT4All) | Decision |
|---|---|---|
| `pyserial` | adapter connection | **Keep. The only one the app needs** |
| `PyQt5`, `PyQtWebEngine` | old interface | Remove |
| `pyusb` | USB-CAN devices | Remove |
| `crcmod` | one VIN plugin | Remove |
| `platformdirs` | finding the user folder | Remove, replaced by a few lines |
| `polib` | no Python code imports it | Remove |
| `pywin32`, `python-can`, `obd`, `requests`, `websockets`, `pybluez-updated`, `bleak` | no code imports them | Remove |
| `pytest` | tests | Keep, for development only |
| `pytest-qt`, `pytest-mock`, `pytest-cov`, `coverage`, `PyQt5-stubs` | old tests and tooling | Remove |

### Data

`ecu.zip` is 416 MB and the unpacked `ecus/` folder is 5.2 GB. The 40 X73 files take **4.4 MB** (0.6 MB compressed).

We make a small `velsatis.zip` from them. It stays on this computer and out of git, as the database does today: its content originates from Renault's DDT2000, so we should not redistribute it. The big files are yours, so they are deleted only if you say so.

## 3. What the app will do

### Pages

| Page | Status |
|---|---|
| **Връзка** (connection) | **New** |
| Живи данни, EGR и педал, Колела | Exist, demo only |
| Кодове за грешки | Exists, demo only |
| Пробег и дюзи | Exists, demo only |
| Записи | Exists, with CSV export |
| **Блокове** (control units found in the car, and all their values) | Exists, demo only |

### What we take from the old interface

| Old feature | Decision |
|---|---|
| Choose port, adapter and speed; WiFi address; test the adapter | **Connection page** |
| Demo mode | Keep |
| Safety confirmation before connecting | Keep, as a short notice |
| Scan the car, identify control units | **Control units page** |
| Automatic reconnect | Keep, but only to the port you chose. The old code also tries every other port |
| Read fault codes | Have it; extend to the other control units |
| Clear fault codes | Yes, in step 8, see section 8 |
| Record and export | Have it, including CSV |
| Full communication log | Keep. We need it to solve problems on the real car |
| Hundreds of ECU screens | Replace later with one read-only "all values" view per control unit |
| Manual commands, expert mode, writing | Drop, for safety |
| ECU, screen and button editors | Drop |
| CAN sniffer, plugins, themes, 16 languages, zoom | Drop |

### Connection page

1. **Choose the adapter.** A list of serial ports with readable names, a refresh button, and a field for a WiFi address. The last one used is preselected. Bluetooth adapters appear as a COM port.
2. **Свържи (connect).** The page shows each step as it happens:
   1. port opens (the usual speeds are tried automatically)
   2. adapter answers, with its name and version
   3. battery voltage at the socket
   4. engine control unit answers on the K-line
   5. engine control unit identified, and the matching definition file chosen
   6. VIN read and shown on screen
3. **When a step fails**, it says which step and what to check. "The adapter works but the car does not answer: is the ignition on?" is different from "nothing answers on this port".
4. **Connected.** The banner changes from `Демо данни` to the adapter's name, with a disconnect button.
5. **Connection lost.** The pages say so and stop showing old values as if they were live. A recording is saved up to that moment.

Demo and car data are never mixed. Every recording is marked with its source.

If the engine unit does not match a definition file we have checked, live data stays off and the page shows the identification. Wrong definitions would give believable but wrong numbers.

## 4. Safety rules

1. **An exact list of allowed requests.** Everything sent to a control unit must be on the list in `readonly.py`. This exists today and stays. The real connection adds only:
   - `2180`: identification
   - `10C0`: open the diagnostic session, as DDT4All does
   - `81` / `82`: start and end the communication. The adapter itself keeps it alive with `3E`
2. **A second check in the adapter code.** It accepts only its own fixed `AT` commands and approved requests. No page can send free text.
3. **No writing** (`3B`, `2E`, `30`, `31`, `27`) anywhere in the code. Clearing faults (`14`) is the only exception, from step 8, through its own confirmed action and never through the reading path.
4. The server is reachable only from this computer (already in place).
5. The page advises connecting while parked, and having a passenger operate the laptop on a test drive.

## 5. Structure

```
ddt4velsatis/
  __main__.py         start the app
  settings.py         folders, last port
  link/
    adapter.py        serial or WiFi port, AT commands, errors
    kline.py          KWP2000: start, switch control unit, request
    readonly.py       the allowed requests
    demo.py           the simulated car
    connection.py     demo or real car, the connection steps, reconnecting
  car/
    definitions.py    load velsatis.zip, decode values
    identify.py       which control unit and version is this
    vehicle.py        what each page reads
    labels.py         Bulgarian fault names
    value_labels.py   Bulgarian names for the all-values view
  recording/          recorder, logs, analysis, CSV
  web/
    server.py
    static/           pages
tools/
  extract_database.py makes velsatis.zip from ecu.zip
tests/
docs/SPEC.md
start.bat  start.py  the double-click start
README.md  LICENSE  pyproject.toml
```

### Python improvements

- **One place talks to the car.** Today each open browser tab triggers its own reads. On the K-line (10.4 kbit/s) that would be slow, so only one read runs at a time and open tabs share its answers.
- **No global state.** DDT4All keeps the connection, settings and errors in shared variables in `options.py`. We use one connection object instead.
- **Real errors instead of text.** The old adapter code returns strings such as `WRONG RESPONSE`, which callers must search for. We raise clear exceptions.
- **A smaller decoder.** The old one also handles XML, editing and writing. We need JSON and reading only.
- **A small K-line module** instead of the 2,080-line `elm.py`. It follows the same command order, including the later fix for vLinker adapters whose first fast init fails.

Python 3.8 and later stays supported until we know which Windows version the laptop has.

### How we make sure the rewrite is correct

Before the old code is removed, we record what it does and test the new code against that:

- **Decoder:** old and new must give identical values for every readable value in all 40 files, over many generated replies.
- **K-line:** old and new must send the same command sequence to a simulated adapter, including failed starts and lost connections.

## 6. Credits and licence

- `LICENSE` (GPL-3.0, called `license.txt` in DDT4All) stays unchanged.
- The README says: based on DDT4All by Cedric Paille and contributors, with a link to the project and the list of contributors now in `version.py`. It also says that this is a modified version and since when, which the licence requires. There is no credits page in the app.
- Files that contain code taken from DDT4All say so at the top.
- The full git history stays, with every author's commits.
- The new name makes clear that this is not the official DDT4All, so problems are not reported to its authors.

## 7. Steps

Each step ends with a working app and passing tests. We stop and look after each one.

| # | Step | Done when |
|---|---|---|
| 0 | **Save.** Commit today's dashboard on a new branch `ddt4velsatis`. `master` keeps the original DDT4All | The work is in git; the original can be opened at any time |
| 1 | **Record the old behaviour** for the comparison tests; make `velsatis.zip` | The recordings and the small database exist |
| 2 | **New package and name.** Move the dashboard to `ddt4velsatis`, with the new decoder | All pages work in demo; the decoder matches the old one |
| 3 | **Clean up.** Remove the old interface, plugins, unused protocols, translations, installers and packages. Put the credits in the README | Fresh install with only `pyserial` works |
| 4 | **Connection page** and K-line module, tested with a simulated adapter | Every step and failure on the page is tested without a car |
| 5 | **First real connection**, parked, ignition on, engine off | The engine unit is identified; values look right |
| 6 | **Engine running**, then a recorded test drive | A 5-minute recording without gaps |
| 7 | **More control units:** the scan page, plus climate, dashboard, tyre pressure and parking brake | They are read on the real car |
| 8 | **Extras:** all-values view, fault clearing, a Windows start file | |

The clean-up is in step 3, before the car works, because the original remains on `master`. If our connection fails in step 5, we can start the original app to find out whether the adapter or our code is the problem.

### What is removed in step 3

- `src/ddt4all/`, all of it, once its useful parts are in the new package
- `locales/`, `resources/`, `scripts/`, `setup_tools/` (31 MB), `.github/`, `.gitmodules`
- `documentation/`, including the ObdLink manuals and DoIP notes
- old tests for removed code

Not touched without asking: `ecu.zip`, `ecus/`, and your recordings in `json/dashboard_logs/`. The recordings are copied to `recordings/`, where the new app keeps them.

## 8. Decisions made

1. **Clearing fault codes: yes**, in step 8, after reading has proved reliable. One control unit at a time, with the codes saved first and a confirmation. It would be the only action that changes anything in the car. Until then the app only reads.
2. **A branch in this folder.** It keeps the history and credits, and the original stays one command away. We never push to the original project's GitHub.

## 9. What we do not know yet

- Whether your adapter handles the K-line. Many cheap ELM327 copies do not. **Testing it now with the original app would remove the biggest risk.**
- Which engine control unit version the car has. All five likely versions use the same layout for the values we read.
- How often live data will refresh. The live page needs six requests per reading; we measure this in step 5 and, if it is slow, read temperatures less often than pressure.
- Whether the climate, dashboard and tyre units report faults as we read them. They have no standard fault request, so the app reads their fault bits from status frames (`21C0`, `2196`).
- Which wheel the tyre unit calls 1, 2, 3 and 4. The app shows its numbers.
