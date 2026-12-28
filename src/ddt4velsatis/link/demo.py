"""A simulated car. It answers with raw ECU bytes, so demo values take the same path as real ones."""
import math
import time

from ddt4velsatis.link.readonly import ALLOWED_REQUESTS

DEMO_VIN = "VF1DEM00000000000"
# An EDC15C, version B200
DEMO_IDENTITY = "61800000000000" + "18" + b"037 ".hex() + "00000000" + "00CB" + "B200" + "000000000000"
SCENARIOS = {
    "healthy": "Изправен, загрял двигател",
    "cold": "Студен старт",
    "boost": "Теч на въздух от турбото",
    "charging": "Слаб алтернатор",
    "injector": "Неравномерна дюза",
    "egr": "Заял EGR клапан",
    "wheel": "Повреден ABS сензор",
}
# (address, fault code): present now?
FAULTS = {
    "boost": {("7A", 6165): True},
    "charging": {("7A", 6186): True, ("01", 20672): False, ("2C", 36930): False},
    "injector": {("7A", 6203): True, ("7A", 6192): False},
    "egr": {("7A", 6164): True},
    "wheel": {("01", 20533): True},
}
INJECTOR_CODES = ("DEMO1A", "DEMO2B", "DEMO3C", "DEMO4D")
UCH_FLAGS = {"charging": ("Défaut feu stop gauche", "    Défaut mémo. feu stop gauche")}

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

    def request(self, address, command):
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
            return DEMO_IDENTITY
        if command == "2181":
            return "6181" + DEMO_VIN.encode("ascii").hex() + "0000"

        ecu = self.ecus[address]
        definition = ecu.find(command)
        length = max([definition.minbytes] + [p.firstbyte for p in definition.positions.values()])
        frame = bytearray(length)
        frame[0], frame[1] = 0x61, int(command[2:4], 16)
        if command == "2194":
            values = {name: 1 for name in UCH_FLAGS.get(self.scenario, ())}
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
