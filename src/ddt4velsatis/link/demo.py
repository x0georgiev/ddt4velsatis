"""A simulated car. It answers with raw ECU bytes, so demo values take the same path as real ones."""
import math
import time

from ddt4velsatis.link.readonly import ALLOWED_REQUESTS

DEMO_VIN = "VF1DEM00000000000"


def _identity(diagnostic, supplier, software, version):
    return f"61800000000000{diagnostic:02X}{supplier.ljust(4).encode('ascii').hex()}00000000{software}{version}000000000000"


DEMO_IDENTITY = _identity(24, "037", "00CB", "B200")  # an EDC15C
# The control units of the simulated car. Those not listed do not answer
IDENTITIES = {
    "7A": DEMO_IDENTITY, "01": _identity(8, "368", "1027", "0081"), "2C": _identity(36, "219", "0104", "0000"),
    "26": _identity(8, "021", "0006", "0001"), "29": _identity(5, "189", "0010", "0000"),
    "51": _identity(12, "020", "0711", "3654"), "08": _identity(4, "021", "0003", "0005"),
    "0D": _identity(0, "AFJ", "B303", "0005"),
}
SCENARIOS = {
    "healthy": "Изправен, загрял двигател",
    "cold": "Студен старт",
    "boost": "Теч на въздух от турбото",
    "charging": "Слаб алтернатор",
    "injector": "Неравномерна дюза",
    "egr": "Заял EGR клапан",
    "wheel": "Повреден ABS сензор",
    "comfort": "Климатик, гуми и ръчна спирачка",
}
# (address, fault code): present now?
FAULTS = {
    "boost": {("7A", 6165): True},
    "charging": {("7A", 6186): True, ("01", 20672): False, ("2C", 36930): False},
    "injector": {("7A", 6203): True, ("7A", 6192): False},
    "egr": {("7A", 6164): True},
    "wheel": {("01", 20533): True},
    "comfort": {("0D", 20851): False},
}
INJECTOR_CODES = ("DEMO1A", "DEMO2B", "DEMO3C", "DEMO4D")
# Units with one bit per fault: (scenario, address, request) -> the bits that are set
FLAGS = {
    ("charging", "26", "2194"): ("Défaut feu stop gauche", "    Défaut mémo. feu stop gauche"),
    ("comfort", "29", "21C0"): ("CO présent sonde évapo", "CO mémo sonde évapo", "panne mémo défaut charge fréon"),
    ("comfort", "51", "21C0"): ("Jauge carburant co memo",),
    ("comfort", "08", "2196"): ("FlagCapteurManquant_ARG", "FlagMémoCapteurManquant_ARG"),
}

# Speed (km/h) through a two-minute drive that repeats
DRIVE = ((0, 0), (14, 0), (24, 45), (28, 47), (42, 90), (62, 92), (72, 125), (88, 122), (110, 0), (120, 0))
KMH_PER_1000_RPM = (8, 16, 26, 37, 47, 56)


def encode(data, position, value, frame):
    """Write a displayed value into a frame: the inverse of Definition.text."""
    raw = round((value * data.divideby - data.offset) / data.step)
    raw = max(-(1 << (data.bitscount - 1)) if data.signed else 0, raw)
    raw = min((1 << (data.bitscount - (1 if data.signed else 0))) - 1, raw)
    size = math.ceil((data.bitscount + position.bitoffset) / 8)
    start = position.firstbyte - 1
    shift = size * 8 - position.bitoffset - data.bitscount
    mask = (1 << data.bitscount) - 1
    current = int.from_bytes(frame[start:start + size], "big")
    current = current & ~(mask << shift) | (raw & mask) << shift
    frame[start:start + size] = current.to_bytes(size, "big")


def speed_at(t):
    t %= DRIVE[-1][0]
    for (t0, v0), (t1, v1) in zip(DRIVE, DRIVE[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * (1 - math.cos(math.pi * (t - t0) / (t1 - t0))) / 2
    return 0


def driving_at(t):
    """(speed, rpm, load 0..1) for the demo drive."""
    speed = speed_at(t)
    accel = speed_at(t + 0.5) - speed_at(t - 0.5)
    load = min(1, max(0, 0.08 + speed / 450 + accel * 0.18))
    gear = next((g for g in KMH_PER_1000_RPM if speed / g < 2.6), KMH_PER_1000_RPM[-1])
    rpm = max(800, speed / gear * 1000) + 8 * math.sin(t * 2.1)
    return speed, rpm, load


def boost_target_at(t):
    speed, rpm, load = driving_at(t)
    return 1010 + 1250 * load * min(1, max(0, (rpm - 1000) / 900))


class DemoTransport:
    def __init__(self, ecus, clock=time.monotonic):
        self.ecus = ecus
        self.clock = clock
        self.set_scenario("healthy")

    def set_scenario(self, name):
        if name not in SCENARIOS:
            raise ValueError("Непозната ситуация")
        self.scenario, self.started = name, self.clock()

    def signals(self, t):
        speed, rpm, load = driving_at(t)
        target = boost_target_at(t)
        boost = (target + boost_target_at(t - 0.6) + boost_target_at(t - 1.2)) / 3 + 6 * math.sin(t * 3)
        if self.scenario == "boost":
            boost = 1010 + (boost - 1010) * 0.45
        coolant = 88 + 1.5 * math.sin(t / 25)
        if self.scenario == "cold":
            coolant = min(coolant, 6 + t * 0.4)
        rail = 270000 + 950000 * load * min(1, rpm / 2200)
        cylinders = [0.3, -0.4, 0.2, -0.1]
        if self.scenario == "injector":
            cylinders = [-1.1, -0.9, 3.4, -1.4]
        ripple = [0.08 * math.sin(t * 1.3 + n) for n in range(4)]
        battery = 14.2 if self.scenario != "charging" else 12.3
        # The EGR valve opens at light load and closes for full power
        opening = max(0, 1 - 2 * load)
        stuck = 1 if self.scenario == "egr" else opening
        egr = 0.9 + 2.2 * opening
        wheels = [speed * n for n in (1.0, 1.004, 0.998, 1.002)]
        if self.scenario == "wheel":
            wheels[2] = 0
        return {
            "armHUBsoll": egr,
            "armHUBist": 0.9 + 2.2 * stuck + 0.03 * math.sin(t * 2),
            "armOFFSET": 0.88,
            "armM_Lsoll": 458 * target / 1010 * (1 - 0.35 * opening),
            "armM_List": 458 * boost / 1010 * (1 - 0.35 * stuck),
            "Etat vanne EGR": 5 + 60 * opening,
            "Diag vanne EGR": 3,
            "Charge utilisée": load,
            "Tension piste 1": 0.7 + 3.3 * load,
            "Tension piste 2": 0.35 + 1.65 * load,
            "Vitesse roue AVG": wheels[0],
            "Vitesse roue AVD": wheels[1],
            "Vitesse roue ARG": wheels[2],
            "Vitesse roue ARD": wheels[3],
            "Régime moteur": rpm,
            "Vitesse véhicule": speed,
            "Température eau": coolant,
            "Température air": 18 + 14 * load,
            "Température carburant": min(41, 12 + t * 0.4) if self.scenario == "cold" else 41 + 2 * math.sin(t / 30),
            "Tension batterie": battery - 0.1 * math.sin(t / 4),
            "Débit air frais": rpm * 0.055 * boost / 1010 * (1 - 0.35 * stuck),
            "Débit injecté": 0 if speed > 5 and load == 0 else 5 + 45 * load,
            "Pression atmosphérique": 1010,
            "Pression sural.": boost,
            "ldmP_Lsoll": target,
            "Pression carburant": rail + 6000 * math.sin(t * 2.7),
            "zumPQsoll": rail,
            "mroLRRI1": cylinders[0] + ripple[0],
            "mroLRRI2": cylinders[1] + ripple[1],
            "mroLRRI3": cylinders[2] + ripple[2],
            "mroLRRI4": cylinders[3] + ripple[3],
        }

    def history(self):
        """Frame 21A0: made-up mileage for the first two engine faults."""
        faults = [(code, now) for (addr, code), now in FAULTS.get(self.scenario, {}).items() if addr == "7A"]
        values = {"Nombre de pannes mémorisées": len(faults),
                  "Km parcourus avec voyant MIL allumé": 38 if faults else 0,
                  "Km parcourus avec voyant gravité 1 allumé": 126 if faults else 0}
        for slot, (code, present) in zip("ab", faults):
            values.update({"Valeur panne " + slot: code, "Panne présente " + slot: int(present),
                           "Occurence " + slot: 4 if present else 1, "Régime 1 " + slot: 2150,
                           "Km parcourus avec panne " + slot: 126 if present else 12})
        return values

    def comfort(self, address, t):
        """Climate, dashboard, tyres and parking brake."""
        speed, rpm, load = driving_at(t)
        missing = self.scenario == "comfort"
        if address == "29":
            blower = 42 + 4 * math.sin(t / 9)
            return {
                "Tension Alimentation": 14.1, "Température évaporateur": 5 + math.sin(t / 12), "Pression Fréon": 12.5,
                "Régime Moteur": rpm, "Info PA": 900, "Mesure vitesse GMV": blower, "Consigne PWM GMV habitacle": blower,
                "Température Eau": 88, "Température intérieure": 22, "Température extérieure": 12, "Vitesse véhicule": speed,
                "Ensoleillement": 210, "Toxicité CO": 4, "Toxicité NO": 6, "Humidité": 41,
                "Pilotage cylindrée compresseur": 55, "Position volet mixage gauche": 35, "Position volet mixage droit": 38,
                "Position volet distribution dégi": 0, "Position volet pieds-ventil": 60, "Vitesse pulseur arrière X73": 20,
                "Tension OV Rhéostaté": 9, "Pilotage éclairage leds": 70, "Présence +12V APC": 1, "Présence +12V ACC": 1,
                "Présence +12V BATT": 1, "Etat cde COMP": 1, "Etat Mode AUTO": 1, "Etat Mode AC": 1, "Moteur tournant": 1,
                "Etat interdiction INJ": 1, "Etat GMV injection": 1, "1er enclenchement compresseur": 1,
                "Recopie mixage gauche": 1.8, "Recopie mixage droit": 1.9,
            }
        if address == "51":
            return {"APC": 1, "Régime moteur seuil 400 tr min": 1, "Vitesse véhicule seuil 15 km h": int(speed > 15),
                    "Type de véhicule": 16, "Unité  de pression pneus": 0, "Présence ACC": 85}
        if address == "08":
            values = {"Etat témoin SSPP": 2 if missing else 0, "Etat Portes": 1, "+APC": 1, "Vitesse véhicule": speed,
                      "Buzzer": 1}
            for wheel, pressure in enumerate((2.3, 2.3, 2.1, 0 if missing else 2.1), 1):
                values[f"Pression roue{wheel}"] = pressure
                values[f"Status roue {wheel}"] = 7
            if missing:
                values.update({"Etat roue 4": 1, "Status roue 4": 4})
            return values
        if address == "0D":
            return {"Tension batterie": 14.1, "Vitesse véhicule": speed, "Vitesse roue arrière gauche": speed,
                    "Vitesse roue arrière droite": speed, "IgnitionSwitch +APC": 1, "Etat moteur": 1, "Régime moteur": rpm,
                    "FPA Motor activations since fabrication": 18240, "MeanEffectiveTorque": 20 * load}
        return {}

    def request(self, address, command):
        if address not in IDENTITIES:
            return ""
        if command not in ALLOWED_REQUESTS.get(address, ()):
            return "7F" + command[:2] + "11"
        if command == "17FF00":
            faults = [(code, now) for (addr, code), now in FAULTS.get(self.scenario, {}).items() if addr == address]
            reply = bytearray([0x57, len(faults)])
            for code, present in faults:
                # Bit 1 from the left: stored. Bit 2: present
                reply += code.to_bytes(2, "big") + bytes([0x60 if present else 0x40])
            return reply.hex()
        if command == "2180":
            return IDENTITIES[address]
        if command == "2181":
            return "6181" + DEMO_VIN.encode("ascii").hex() + "0000"

        ecu = self.ecus[address]
        definition = ecu.find(command)
        length = max([definition.minbytes] + [p.firstbyte for p in definition.positions.values()])
        frame = bytearray(length)
        frame[0], frame[1] = 0x61, int(command[2:4], 16)
        if (self.scenario, address, command) in FLAGS:
            values = {name: 1 for name in FLAGS[self.scenario, address, command]}
        elif address not in ("7A", "01"):
            values = self.comfort(address, self.clock() - self.started)
        elif command == "21A0":
            values = self.history()
        elif command == "21DA00":
            values = {"Status IMA": 2}
        elif command == "21DAFF":
            values = {f"Corrections IMA - Injecteur {n + 1}": int.from_bytes(code.encode("ascii"), "big")
                      for n, code in enumerate(INJECTOR_CODES)}
        else:
            values = self.signals(self.clock() - self.started)
        for name, value in values.items():
            if name in definition.positions:
                encode(ecu.values[name], definition.positions[name], value, frame)
        return frame.hex()
