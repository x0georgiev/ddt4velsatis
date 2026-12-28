"""What the dashboard reads from a Vel Satis, decoded with DDT4All's own ECU definitions."""
import json
import os
import re
import tempfile
import zipfile

from ddt4all.core.ecu.ecu_file import EcuFile
from ddt4all.dashboard.labels import fault_name
from ddt4all.dashboard.readonly import EcuError

ENGINE = "7A"
ABS = "01"
LOW_BOOST_READINGS = 3
EGR_READINGS = 5
WHEEL_READINGS = 3

# VA, VB2, VB3 and VC1 variants of the EDC15C share the layout of every signal used below
SYSTEMS = (
    {"address": "7A", "name": "Двигател", "file": "EDC_15C_C___VB2___IMA_v1.3.json", "faults": "17FF00"},
    {"address": "01", "name": "ABS / ESP", "file": "ABS_ESP_MK60_v18.json", "faults": "17FF00"},
    {"address": "2C", "name": "Еърбег", "file": "ACU3_MK2_X74___X73.json", "faults": "17FF00"},
    {"address": "26", "name": "Бордови компютър (UCH)", "file": "UCH___M2S_X74_et_X73.json", "faults": "2194"},
)
NOT_COVERED = ("Климатик", "Арматурно табло", "Автоматична скоростна кутия", "Налягане в гумите", "Ръчна спирачка")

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


def _table(rows):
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
IMA_STATUS = {0: "Не се използват", 2: "Въведени", 4: "Не са въведени"}


def load_definitions(database):
    """Load the ECU files used by the dashboard from ecu.zip."""
    ecus = {}
    with zipfile.ZipFile(database) as archive, tempfile.TemporaryDirectory() as folder:
        for system in SYSTEMS:
            content = json.loads(archive.read(system["file"]))
            path = os.path.join(folder, "ecu.json")
            # EcuFile opens files with the system encoding, so keep the copy plain ASCII
            with open(path, "w", encoding="ascii") as out:
                json.dump(content, out)
            ecus[system["address"]] = EcuFile(path, True)
    return ecus


def find_request(ecu, command):
    """The definition that decodes the reply to these bytes; several can share them."""
    matches = [r for r in ecu.requests.values() if r.sentbytes == command and r.dataitems]
    for request in matches:
        if request.name == "ReadDTC":
            return request
    if not matches:
        raise KeyError("No definition for %s in %s" % (command, ecu.ecuname))
    return matches[0]


class Vehicle:
    def __init__(self, link, ecus):
        self.link = link
        self.ecus = ecus
        self._streaks = {}

    def _decode(self, address, request, name, reply):
        ecu = self.ecus[address]
        return ecu.data[name].getDisplayValue(reply, request.dataitems[name], ecu.endianness)

    def _raw(self, address, command, name, reply):
        """The undecoded number, or None if the reply is too short to hold it."""
        ecu = self.ecus[address]
        text = ecu.data[name].getHexValue(reply, find_request(ecu, command).dataitems[name], ecu.endianness)
        return None if text is None else int(text, 16)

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
                errors.append("%s: %s" % (command, error))
        values = {}
        for signal in signals:
            values[signal["key"]] = None
            if signal["request"] in replies:
                request = find_request(self.ecus[address], signal["request"])
                text = self._decode(address, request, signal["source"], replies[signal["request"]])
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
        values["egr_circuit"] = CIRCUIT.get(state)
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
        names = self.ecus[ENGINE].data["FirstDTC"].lists
        faults = []
        for slot in ("a", "b"):
            code = raw("Valeur panne " + slot)
            if not code:
                continue
            speed = raw("Régime 1 " + slot)
            fault = _fault(names.get(code, "Код %04X" % code), "%04X" % code, raw("Panne présente " + slot) == 1)
            faults.append({**fault, "km": raw("Km parcourus avec panne " + slot), "times": raw("Occurence " + slot),
                           "rpm": None if speed is None else speed * 25})
        return {"count": count, "mil_km": lamps[0], "service_km": lamps[1], "faults": faults}

    def _injectors(self):
        reply = self.link.request(ENGINE, "21DAFF")
        codes = []
        for number in range(1, 5):
            raw = self._raw(ENGINE, "21DAFF", "Corrections IMA - Injecteur %d" % number, reply)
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

    def health_check(self):
        systems = []
        for system in SYSTEMS:
            result = {"name": system["name"], "address": system["address"], "faults": [], "error": None}
            try:
                reply = self.link.request(system["address"], system["faults"])
                read = self._fault_records if system["faults"] == "17FF00" else self._fault_flags
                result["faults"] = read(system, reply)
            except EcuError as error:
                result["error"] = str(error)
            systems.append(result)
        try:
            vin, vin_error = self.read_vin(), None
        except EcuError as error:
            vin, vin_error = None, str(error)
        return {"systems": systems, "vin": vin, "vin_error": vin_error, "not_covered": list(NOT_COVERED)}

    def _fault_records(self, system, reply):
        """Service 17: a count, then three bytes per fault."""
        request = find_request(self.ecus[system["address"]], system["faults"])
        data = bytes.fromhex(reply)
        if len(data) < 2 or len(data) < 2 + 3 * data[1]:
            # Never show a cut-off list as if it were the whole one
            raise EcuError("Непълен списък с грешки")
        lists = self.ecus[system["address"]].data["FirstDTC"].lists
        present_key = "Current Failure" if "Current Failure" in request.dataitems else "Present Failure"
        faults = []
        for index in range(data[1]):
            record = data[2 + 3 * index:5 + 3 * index]
            frame = (data[:2] + record).hex()
            code = record[0] << 8 | record[1]
            present = self._decode(system["address"], request, present_key, frame)
            faults.append(_fault(lists.get(code, "Код %04X" % code), "%04X" % code, present == "Yes"))
        return faults

    def _fault_flags(self, system, reply):
        """UCH: one bit per fault, present faults first and their stored copies from byte 22."""
        request = find_request(self.ecus[system["address"]], system["faults"])
        if len(reply) // 2 < request.minbytes:
            raise EcuError("Непълен списък с грешки")
        faults = {}
        for name, item in request.dataitems.items():
            data = self.ecus[system["address"]].data[name]
            if data.bitscount != 1 or "faut" not in name:
                continue
            if self._decode(system["address"], request, name, reply) == "1":
                present = item.firstbyte < 22
                fault = _fault(name.strip(), None, present)
                # The same fault is usually flagged as both present and stored
                known = faults.get(fault["name"])
                if known is None or present:
                    faults[fault["name"]] = fault
        return list(faults.values())


def _fault(original, code, present):
    return {"name": fault_name(original), "original": original, "code": code, "present": present}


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
