"""What the app reads from a Vel Satis."""
from __future__ import annotations

import re
from typing import Any

from ddt4velsatis.car.identify import match, read_identity
from ddt4velsatis.car.labels import FLAG_FAULTS, fault_name, is_stored
from ddt4velsatis.car.value_labels import FRAMES, UNITS, VALUES, text_name
from ddt4velsatis.link.readonly import ALLOWED_REQUESTS, EcuError, NoAnswer

ENGINE = "7A"
ABS = "01"
LOW_BOOST_READINGS = 3
EGR_READINGS = 5
WHEEL_READINGS = 3

# The variants of the EDC15C store every signal used below in the same place, so one definition serves them all
ENGINE_FILES = {"EDC_15C_C___VA1_a_VA5___IMA_evol1.json", "EDC_15C_C___VB2___IMA_v1.3.json",
                "EDC_15C_C___VB3___IMA_evol1.json", "EDC_15C_C___VC1__IMA_evol1.json"}
SYSTEMS = (
    {"address": "7A", "name": "Двигател", "file": "EDC_15C_C___VB2___IMA_v1.3.json", "faults": "17FF00"},
    {"address": "01", "name": "ABS / ESP", "file": "ABS_ESP_MK60_v18.json", "faults": "17FF00"},
    {"address": "2C", "name": "Еърбег", "file": "ACU3_MK2_X74___X73.json", "faults": "17FF00"},
    {"address": "26", "name": "Бордови компютър (UCH)", "file": "UCH___M2S_X74_et_X73.json", "faults": "2194"},
    {"address": "29", "name": "Климатик", "file": "Clim_X74_X73_Version_K.json", "faults": "21C0"},
    {"address": "51", "name": "Арматурно табло", "file": "tdbX73.json", "faults": "21C0"},
    {"address": "08", "name": "Налягане в гумите", "file": "UCE_SSPP.json", "faults": "2196"},
    {"address": "0D", "name": "Електрическа ръчна спирачка", "file": "FPA_J84_B73_J81_V1.06.json", "faults": "17FF00"},
    # Depend on the equipment of the car: read only from the page with the control units
    {"address": "6E", "name": "Автоматична скоростна кутия", "file": "SU2001__V1.json", "faults": "17FF00"},
    {"address": "07", "name": "Ксенонови фарове", "file": "Coslad_M2S.json", "faults": "17FF00"},
    {"address": "0E", "name": "Парктроник", "file": "AAPSoftV5.2_JR77ph2.json", "faults": "17FF00"},
    {"address": "0B", "name": "Адаптивен темпомат", "file": "ACC_X73v2.json", "faults": "17FF00"},
    {"address": "1A", "name": "Допълнително отопление", "file": "Add_Heater_V01.json", "faults": "17FF00"},
)
BY_ADDRESS = {s["address"]: s for s in SYSTEMS}
DEFINITION_FILES = {s["address"]: s["file"] for s in SYSTEMS}
# Other versions of the same control units. Any other file for the address is for another car or engine
OTHER_FILES = {"7A": ENGINE_FILES, "51": {"tdbX74_X73.json"}, "6E": {"su2001_B73-J81phII_V3.json"},
               "07": {"Coslad_J84ph2_APVU_0101.json"}}
MAIN, USUAL = SYSTEMS[:4], SYSTEMS[:8]  # read with every recording; read on the page with the faults
PRESENT = ("Current Failure", "Present Failure", "Panne_presente")

# key, label, unit, decimals, request, name in the database, factor to the displayed unit
_SIGNALS = (
    ("rpm", "Обороти", "об/мин", 0, "21AA", "Régime moteur", 1),
    ("speed", "Скорост", "km/h", 0, "21AA", "Vitesse véhicule", 1),
    ("coolant", "Охладителна течност", "°C", 0, "21A9", "Température eau", 1),
    ("air_temp", "Температура на въздуха", "°C", 0, "21A9", "Température air", 1),
    ("fuel_temp", "Температура на горивото", "°C", 0, "21A9", "Température carburant", 1),
    ("battery", "Акумулатор", "V", 1, "21A9", "Tension batterie", 1),
    ("airflow", "Дебит на въздуха", "kg/h", 0, "21A9", "Débit air frais", 1),
    ("injected", "Впръскано гориво", "mm³/ход", 1, "21AB", "Débit injecté", 1),
    ("boost", "Налягане на турбото", "bar", 2, "21A9", "Pression sural.", 0.001),
    ("boost_target", "Налягане на турбото, зададено", "bar", 2, "21B0", "ldmP_Lsoll", 0.001),
    ("rail", "Налягане в рейката", "bar", 0, "21A9", "Pression carburant", 0.001),
    ("rail_target", "Налягане в рейката, зададено", "bar", 0, "21B2", "zumPQsoll", 0.001),
    ("cyl1", "Цилиндър 1", "mm³", 2, "21B4", "mroLRRI1", 1),
    ("cyl2", "Цилиндър 2", "mm³", 2, "21B4", "mroLRRI2", 1),
    ("cyl3", "Цилиндър 3", "mm³", 2, "21B4", "mroLRRI3", 1),
    ("cyl4", "Цилиндър 4", "mm³", 2, "21B4", "mroLRRI4", 1),
)


def _table(rows) -> tuple[dict[str, Any], ...]:
    return tuple(dict(zip(("key", "label", "unit", "digits", "request", "source", "factor"), row)) for row in rows)


SIGNALS = _table(_SIGNALS)
EGR_SIGNALS = _table((
    ("egr_position", "Положение на EGR", "V", 2, "21B3", "armHUBist", 1),
    ("egr_position_target", "Положение на EGR, зададено", "V", 2, "21B3", "armHUBsoll", 1),
    ("air_mass", "Маса на въздуха", "mg/ход", 0, "21B3", "armM_List", 1),
    ("air_mass_target", "Маса на въздуха, зададена", "mg/ход", 0, "21B3", "armM_Lsoll", 1),
    ("egr_duty", "Управление на EGR", "%", 0, "21AC", "Etat vanne EGR", 1),
    # A fraction rounded to one decimal in the database: read_egr() works it out from the raw number
    ("pedal", "Педал на газта", "%", 0, "21AA", "Charge utilisée", 100),
    ("atmospheric", "Атмосферно налягане", "hPa", 0, "21A9", "Pression atmosphérique", 1),
    ("pedal_1", "Педал, писта 1", "V", 2, "21AA", "Tension piste 1", 1),
    ("pedal_2", "Педал, писта 2", "V", 2, "21AA", "Tension piste 2", 1),
    ("egr_zero", "Нулево положение на EGR", "V", 2, "21B3", "armOFFSET", 1),
))
WHEEL_SIGNALS = _table((
    ("wheel_fl", "Предно ляво", "km/h", 1, "21C0", "Vitesse roue AVG", 1),
    ("wheel_fr", "Предно дясно", "km/h", 1, "21C0", "Vitesse roue AVD", 1),
    ("wheel_rl", "Задно ляво", "km/h", 1, "21C0", "Vitesse roue ARG", 1),
    ("wheel_rr", "Задно дясно", "km/h", 1, "21C0", "Vitesse roue ARD", 1),
))
WHEELS = tuple(s["key"] for s in WHEEL_SIGNALS)
# Shown on the page but worked out here or not a number
EXTRA = (
    {"key": "egr_circuit", "label": "Верига на EGR клапана", "unit": "", "digits": 0},
    {"key": "wheel_spread", "label": "Най-голяма разлика", "unit": "km/h", "digits": 1},
)
CIRCUIT = {0: "Късо към маса", 1: "Късо към +12 V", 2: "Прекъсната", 3: "Изправна"}
for _address, _signals in ((ENGINE, EGR_SIGNALS + SIGNALS), (ABS, WHEEL_SIGNALS)):
    VALUES.setdefault(_address, {}).update({s["source"]: s["label"] for s in _signals})
IMA_STATUS = {0: "Не се използват", 2: "Въведени", 4: "Не са въведени"}


class Vehicle:
    def __init__(self, link, ecus, library=None):
        self.link = link
        self.ecus = ecus
        self.library = library
        self._streaks = {}

    def _raw(self, address, command, name, reply):
        ecu = self.ecus[address]
        return ecu.raw(ecu.find(command), name, reply)

    def _lasting(self, name, holds, readings):
        """True once a condition has held for this many readings in a row."""
        self._streaks[name] = self._streaks.get(name, 0) + 1 if holds else 0
        return self._streaks[name] >= readings

    def _read_signals(self, address, signals):
        """A signal whose frame could not be read is None."""
        replies, errors = {}, []
        for command in dict.fromkeys(s["request"] for s in signals):
            try:
                replies[command] = self.link.request(address, command)
            except EcuError as error:
                errors.append(f"{command}: {error}")
        values = {}
        for signal in signals:
            values[signal["key"]] = None
            if signal["request"] in replies:
                ecu = self.ecus[address]
                text = ecu.text(ecu.find(signal["request"]), signal["source"], replies[signal["request"]])
                if text is not None:
                    values[signal["key"]] = round(float(text) * signal["factor"], 4)
        return values, errors, replies

    def read_live(self):
        values, errors, _ = self._read_signals(ENGINE, SIGNALS)
        # The turbo needs a moment to follow every change of target: only a lasting gap counts
        low_boost = self._lasting("boost", boost_is_low(values), LOW_BOOST_READINGS)
        return {"values": values, "warnings": warnings(values, low_boost), "errors": errors}

    def read_egr(self):
        values, errors, replies = self._read_signals(ENGINE, EGR_SIGNALS)
        if "21AA" in replies:
            # 0 to 10000. The definition of the VA variant, which divides by 100, confirms the scale
            pedal = self._raw(ENGINE, "21AA", "Charge utilisée", replies["21AA"])
            values["pedal"] = None if pedal is None else pedal / 100
        found = []
        state = self._raw(ENGINE, "21AC", "Diag vanne EGR", replies["21AC"]) if "21AC" in replies else None
        values["egr_circuit"] = None if state is None else CIRCUIT.get(state)
        if state is not None and state != 3:
            found.append({"signal": "egr_circuit", "text": "Проверете кабелите и клапана"})
        actual, target = values["egr_position"], values["egr_position_target"]
        away = actual is not None and target is not None and abs(actual - target) > 0.5
        if self._lasting("egr", away, EGR_READINGS):
            found.append({"signal": "egr_position", "text": "Не следва зададеното"})
        return {"values": values, "warnings": found, "errors": errors}

    def read_wheels(self):
        values, errors, _ = self._read_signals(ABS, WHEEL_SIGNALS)
        known = [values[k] for k in WHEELS if values[k] is not None]
        values["wheel_spread"] = round(max(known) - min(known), 2) if len(known) == 4 else None
        found = []
        for key in WHEELS:
            if self._lasting(key, wheel_is_off(values, key), WHEEL_READINGS):
                found.append({"signal": key, "text": "Различава се от другите"})
        return {"values": values, "warnings": found, "errors": errors}

    def read_history(self):
        """What the engine ECU remembers: mileage with faults, and the injector codes."""
        result = {}
        for name, read in (("mileage", self._mileage), ("injectors", self._injectors)):
            try:
                result[name] = {**read(), "error": None}
            except EcuError as error:
                result[name] = {"error": str(error)}
        return result

    def _mileage(self):
        reply = self.link.request(ENGINE, "21A0")

        def raw(name):
            return self._raw(ENGINE, "21A0", name, reply)

        count = raw("Nombre de pannes mémorisées")
        lamps = raw("Km parcourus avec voyant MIL allumé"), raw("Km parcourus avec voyant gravité 1 allumé")
        if count is None or None in lamps:
            raise EcuError("Непълен отговор")
        names = self.ecus[ENGINE].values["FirstDTC"].lists
        faults = []
        for slot in ("a", "b"):
            code = raw("Valeur panne " + slot)
            if not code:
                continue
            speed = raw("Régime 1 " + slot)
            fault = _fault(names.get(code, f"Код {code:04X}"), f"{code:04X}", raw("Panne présente " + slot) == 1)
            faults.append({**fault, "km": raw("Km parcourus avec panne " + slot), "times": raw("Occurence " + slot),
                           "rpm": None if speed is None else speed * 25})
        return {"count": count, "mil_km": lamps[0], "service_km": lamps[1], "faults": faults}

    def _injectors(self):
        reply = self.link.request(ENGINE, "21DAFF")
        codes = []
        for number in range(1, 5):
            raw = self._raw(ENGINE, "21DAFF", f"Corrections IMA - Injecteur {number}", reply)
            if raw is None:
                raise EcuError("Непълен отговор")
            codes.append(injector_code(raw.to_bytes(6, "big")))
        status = self._raw(ENGINE, "21DA00", "Status IMA", self.link.request(ENGINE, "21DA00"))
        return {"codes": codes, "status": IMA_STATUS.get(status, "Неизвестно")}

    def read_vin(self):
        # 17 characters, then two CRC bytes
        data = bytes.fromhex(self.link.request(ENGINE, "2181"))[2:19]
        vin = data.decode("ascii", errors="replace")
        if not re.match(r"^[A-Z0-9]{17}$", vin):
            raise EcuError("В управляващия блок няма четим VIN")
        return vin

    def _read_faults(self, system, ecu):
        result = {"name": system["name"], "address": system["address"], "faults": [], "error": None}
        try:
            reply = self.link.request(system["address"], system["faults"])
            read = self._fault_records if system["faults"] == "17FF00" else self._fault_flags
            result["faults"] = read(system, ecu, reply)
        except EcuError as error:
            result["error"] = str(error)
        return result

    def _identify(self, address):
        """(definition to use, whether it is for this version, the version as text)"""
        system = BY_ADDRESS[address]
        try:
            identity = read_identity(self.link.request(address, "2180"))
        except NoAnswer:
            raise
        except EcuError:
            return self.ecus[address], False, ""  # it answers, but does not say what it is
        library = self.library
        found = match(library.index, address, identity) if library else None
        if library is None or found is None or found[0] not in {system["file"], *OTHER_FILES.get(address, ())}:
            return self.ecus[address], False, str(identity)
        ecu = self.ecus[address] if found[0] == system["file"] else library.get(found[0])
        return ecu, True, str(identity)

    def read_unit(self, address):
        """Is this control unit in the car, which version is it, and does it remember faults?"""
        system = BY_ADDRESS[address]
        result = {"address": address, "name": system["name"], "present": False, "known": False, "version": "",
                  "faults": [], "error": None}
        try:
            ecu, known, version = self._identify(address)
        except NoAnswer:
            return result
        found = self._read_faults(system, ecu)
        return {**result, "present": True, "known": known, "version": version,
                "faults": found["faults"], "error": found["error"]}

    def read_values(self, address):
        """Everything the control unit reports, as it is described in the database."""
        ecu, known, version = self._identify(address)
        groups, titles = [], FRAMES.get(address, {})
        commands = {r.command for r in ecu.requests.values() if r.positions} & ALLOWED_REQUESTS[address]
        # What has a Bulgarian name comes first
        for command in sorted(commands - {"17FF00"}, key=lambda c: (list(titles).index(c) if c in titles else 99, c)):
            request = ecu.find(command)
            group = {"command": command, "title": titles.get(command), "original": request.name, "values": [], "error": None}
            groups.append(group)
            try:
                reply = self.link.request(address, command)
            except EcuError as error:
                group["error"] = str(error)
                continue
            order = sorted(request.positions.items(), key=lambda p: (p[1].firstbyte, p[1].bitoffset))
            group["values"] = [_shown(ecu, address, request, name, reply) for name, _ in order]
        return {"address": address, "name": BY_ADDRESS[address]["name"], "known": known, "version": version,
                "groups": groups}

    def read_faults(self):
        return self.health_check(USUAL)

    def health_check(self, systems=MAIN):
        systems = [self._read_faults(system, self.ecus[system["address"]]) for system in systems]
        try:
            vin, vin_error = self.read_vin(), None
        except EcuError as error:
            vin, vin_error = None, str(error)
        return {"systems": systems, "vin": vin, "vin_error": vin_error}

    def _fault_records(self, system, ecu, reply):
        """Service 17: a count, then three bytes per fault."""
        request = ecu.find(system["faults"])
        data = bytes.fromhex(reply)
        if len(data) < 2 or len(data) < 2 + 3 * data[1]:
            # Never show a cut-off list as if it were the whole one
            raise EcuError("Непълен списък с грешки")
        lists = ecu.values["FirstDTC"].lists
        present_key = next(key for key in PRESENT if key in request.positions)
        faults = []
        for index in range(data[1]):
            record = data[2 + 3 * index:5 + 3 * index]
            frame = (data[:2] + record).hex()
            code = record[0] << 8 | record[1]
            present = ecu.raw(request, present_key, frame) == 1
            faults.append(_fault(lists.get(code, f"Код {code:04X}"), f"{code:04X}", present))
        return faults

    def _fault_flags(self, system, ecu, reply):
        """One bit per fault. Present faults and their stored copies have separate bits."""
        listed = FLAG_FAULTS.get(system["address"])
        request = ecu.find(system["faults"])
        if len(reply) // 2 < request.minbytes:
            raise EcuError("Непълен списък с грешки")
        faults = {}
        for name, position in request.positions.items():
            if ecu.values[name].bitscount != 1 or (name not in listed if listed else "faut" not in name):
                continue
            if ecu.raw(request, name, reply) == 1:
                # UCH: the stored copies start at byte 22. The others say it in the name
                present = not is_stored(name) if listed else position.firstbyte < 22
                fault = _fault(name.strip(), None, present)
                # The same fault is usually flagged as both present and stored
                known = faults.get(fault["name"])
                if known is None or present:
                    faults[fault["name"]] = fault
        return list(faults.values())


def _fault(original, code, present):
    return {"name": fault_name(original), "original": original, "code": code, "present": present}


def _shown(ecu, address, request, name, reply):
    """One line of the page with all values."""
    value, text = ecu.values[name], ecu.text(request, name, reply)
    if text is None:
        shown = None
    elif value.bytesascii:
        shown = "".join(c for c in text if c.isprintable()).strip()
    elif value.scaled:
        shown = f"{float(text):.3f}".rstrip("0").rstrip(".") if "." in text and not value.format else text
    elif ecu.raw(request, name, reply) in value.lists:
        shown = text_name(text)
    else:
        shown = "0x" + text.upper()  # the database does not say what the number means
    original = name.strip()
    return {"name": VALUES.get(address, {}).get(name), "original": original, "value": shown,
            "unit": UNITS.get(value.unit.lower(), value.unit) if value.scaled else ""}


def relabel(health):
    """Give a health check from a recorded log today's names, whatever language it was saved in."""
    names = {s["address"]: s["name"] for s in SYSTEMS}
    for system in health["systems"] if health else ():
        system["name"] = names.get(system.get("address"), system["name"])
        for fault in system["faults"]:
            fault["name"] = fault_name(fault["original"])


def injector_code(data):
    """Newer Bosch ECUs in the database store this code as text. This one does not say, so show bytes if it is not."""
    text = data.decode("ascii", errors="replace")
    return text if re.match(r"^[A-Z0-9]{6}$", text) else data.hex(" ").upper()


def wheel_is_off(values, key):
    """Compare a wheel with the middle one of the other three. In a tight bend wheels differ by about 15%."""
    others = sorted(values[k] for k in WHEELS if k != key and values[k] is not None)
    if values[key] is None or len(others) < 3:
        return False
    return abs(values[key] - others[1]) > max(3, 0.2 * others[1])


def boost_is_low(values):
    boost, target = values["boost"], values["boost_target"]
    return boost is not None and target is not None and target > 1.4 and target - boost > 0.3


def warnings(values, low_boost):
    """Rules of thumb, not Renault limits."""
    found = []
    running = (values["rpm"] or 0) > 600
    if values["coolant"] is not None and values["coolant"] >= 110:
        found.append({"signal": "coolant", "text": "Двигателят прегрява"})
    if running and values["battery"] is not None and values["battery"] < 13:
        found.append({"signal": "battery", "text": "Ниско зареждане"})
    if low_boost:
        found.append({"signal": "boost", "text": "Ниско налягане на турбото"})
    return found
