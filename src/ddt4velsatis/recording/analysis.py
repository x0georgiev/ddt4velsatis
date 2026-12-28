"""What a recorded log shows. The limits are rules of thumb, not Renault values."""
from ddt4velsatis.car.vehicle import SIGNALS

OK, ATTENTION, UNKNOWN = "ok", "attention", "unknown"
GAP = 3.5  # seconds without a reading that end a continuous stretch


def analyse(log):
    samples = log["samples"]
    return {
        "checks": [check(samples) for check in (boost, rail_pressure, charging, coolant, cylinders)]
        + [fault_codes(log), completeness(samples)],
        "statistics": [statistics(samples, s["key"]) for s in SIGNALS],
        "seconds": samples[-1]["t"] - samples[0]["t"] if samples else 0,
    }


def clock(seconds):
    minutes, rest = divmod(int(seconds), 60)
    return f"{minutes}:{rest:02d}"


def statistics(samples, key):
    values = [s["values"].get(key) for s in samples]
    values = [v for v in values if v is not None]
    if not values:
        return {"key": key, "min": None, "avg": None, "max": None}
    return {"key": key, "min": min(values), "avg": sum(values) / len(values), "max": max(values)}


def usable(samples, *keys):
    return [s for s in samples if all(s["values"].get(k) is not None for k in keys)]


def running(samples, *keys):
    return [s for s in usable(samples, "rpm", *keys) if s["values"]["rpm"] > 600]


def stretches(samples, keys, test, seconds):
    """[start, end] of every period of at least this long in which the test always holds."""
    found, start, last = [], None, None
    for sample in samples:
        holds = all(sample["values"].get(k) is not None for k in keys) and test(sample["values"])
        if start is not None and (not holds or sample["t"] - last > GAP):
            found.append([start, last])
            start = None
        if holds:
            start = sample["t"] if start is None else start
            last = sample["t"]
    if start is not None:
        found.append([start, last])
    return [f for f in found if f[1] - f[0] >= seconds]


def result(name, status, detail, signal=None, spans=()):
    return {"name": name, "status": status, "detail": detail, "signal": signal, "spans": list(spans)}


def times(spans):
    text = ", ".join(clock(a) for a, _ in spans[:3])
    return "в " + text + (f" и още {len(spans) - 3} пъти" if len(spans) > 4 else " и още веднъж" if len(spans) > 3 else "")


def boost(samples):
    keys = ("boost", "boost_target")
    loaded = [s for s in usable(samples, *keys) if s["values"]["boost_target"] > 1.4]
    if len(loaded) < 5:
        return result("Налягане на турбото", UNKNOWN, "В записа няма силно ускорение, затова турбото не може да се оцени.")
    # Two seconds is longer than the normal delay of a healthy turbo
    low = stretches(samples, keys, lambda v: v["boost_target"] > 1.4 and v["boost_target"] - v["boost"] > 0.3, 1.9)
    high = stretches(samples, keys, lambda v: v["boost"] > 1.4 and v["boost"] - v["boost_target"] > 0.3, 1.9)
    if low:
        gap = max(s["values"]["boost_target"] - s["values"]["boost"] for s in loaded)
        return result("Налягане на турбото", ATTENTION, f"До {gap:.2f} bar под зададеното, {times(low)}. Възможни причини: пробит маркуч, "
                      "вакуум или управление на турбото, турбокомпресор.", "boost", low)
    if high:
        return result("Налягане на турбото", ATTENTION, f"Над зададеното {times(high)}. Възможна причина: управление на турбото.",
                      "boost", high)
    highest = max(s["values"]["boost"] for s in loaded)
    return result("Налягане на турбото", OK, f"Следва зададеното. Най-високо: {highest:.2f} bar.")


def rail_pressure(samples):
    keys = ("rpm", "rail", "rail_target")
    if len(running(samples, *keys)) < 10:
        return result("Налягане в рейката", UNKNOWN, "Няма достатъчно данни при работещ двигател.")
    off = stretches(samples, keys, lambda v: v["rpm"] > 600 and v["rail_target"] > 0
                    and abs(v["rail"] - v["rail_target"]) > 0.15 * v["rail_target"], 1.9)
    if off:
        return result("Налягане в рейката", ATTENTION, f"Над 15% разлика от зададеното {times(off)}. Възможни причини: горивен филтър, "
                      "помпа високо налягане, регулатор на налягането, обратка на дюзите.", "rail", off)
    return result("Налягане в рейката", OK, "Следва зададеното.")


def charging(samples):
    volts = [s["values"]["battery"] for s in running(samples, "battery")]
    if len(volts) < 10:
        return result("Зареждане", UNKNOWN, "Няма достатъчно данни при работещ двигател.")
    keys = ("rpm", "battery")
    low = stretches(samples, keys, lambda v: v["rpm"] > 600 and v["battery"] < 13, 5)
    high = stretches(samples, keys, lambda v: v["rpm"] > 600 and v["battery"] > 15, 5)
    average = sum(volts) / len(volts)
    if low or high:
        level = "Ниско" if low else "Високо"
        return result("Зареждане", ATTENTION, f"{level} напрежение при работещ двигател, средно {average:.1f} V. Възможни причини: "
                      "алтернатор, ремък, лоша връзка.", "battery", low or high)
    return result("Зареждане", OK, f"Средно {average:.1f} V при работещ двигател.")


def coolant(samples):
    found = usable(samples, "coolant")
    if not found:
        return result("Охладителна течност", UNKNOWN, "Няма данни за температурата.")
    first, last = found[0]["values"]["coolant"], found[-1]["values"]["coolant"]
    peak = max(s["values"]["coolant"] for s in found)
    if peak >= 110:
        return result("Охладителна течност", ATTENTION, f"Достигна {peak:.0f} °C. Спрете автомобила и открийте причината.", "coolant",
                      stretches(samples, ("coolant",), lambda v: v["coolant"] >= 110, 0))
    warm_up = running(samples, "coolant")
    if len(warm_up) > 1 and warm_up[-1]["t"] - warm_up[0]["t"] >= 900 and last < 70:
        return result("Охладителна течност", ATTENTION, f"Само {last:.0f} °C след 15 минути. Възможна причина: термостат.",
                      "coolant")
    return result("Охладителна течност", OK, f"От {first:.0f} до {last:.0f} °C, най-висока {peak:.0f} °C.")


def cylinders(samples):
    keys = ("cyl1", "cyl2", "cyl3", "cyl4")
    idle = [s for s in running(samples, "speed", "coolant", *keys)
            if s["values"]["rpm"] < 1000 and s["values"]["speed"] < 3 and s["values"]["coolant"] >= 60]
    if len(idle) < 10:
        return result("Баланс на цилиндрите", UNKNOWN, "Нужни са поне 10 секунди на празен ход при загрял двигател.")
    average = [sum(s["values"][k] for s in idle) / len(idle) for k in keys]
    differences = [average[i] - (sum(average) - average[i]) / 3 for i in range(4)]
    worst = max(range(4), key=lambda i: abs(differences[i]))
    difference = differences[worst]
    if abs(difference) > 2.5:
        return result("Баланс на цилиндрите", ATTENTION, f"На празен ход цилиндър {worst + 1} се различава от останалите с {difference:+.1f} mm³. "
                      "Възможни причини: дюза, компресия.")
    return result("Баланс на цилиндрите", OK, f"Равномерен на празен ход, най-голяма разлика {abs(difference):.1f} mm³.")


def fault_codes(log):
    name = "Кодове за грешки"
    health = log["health_end"] or log["health_start"]
    if not health:
        return result(name, UNKNOWN, "Не са прочетени.")

    def codes(check):
        return {(s["name"], f["code"], f["original"]) for s in check["systems"] for f in s["faults"]}

    faults = [f for s in health["systems"] for f in s["faults"]]
    unread = [s["name"] for s in health["systems"] if s["error"]]
    new = set()
    if log["health_start"] and log["health_end"]:
        readable_before = {s["name"] for s in log["health_start"]["systems"] if not s["error"]}
        new = {c for c in codes(log["health_end"]) - codes(log["health_start"]) if c[0] in readable_before}
    parts = []
    if faults:
        present = sum(f["present"] for f in faults)
        parts.append(f"Открити: {len(faults)}, от тях активни: {present}.")
    if new:
        parts.append(f"Появили се по време на записа: {len(new)}.")
    if unread:
        parts.append(f"Непрочетени: {', '.join(unread)}.")
    if faults:
        return result(name, ATTENTION, " ".join(parts))
    return result(name, UNKNOWN if unread else OK, " ".join(parts) or "Няма грешки в прочетените системи.")


def completeness(samples):
    name = "Качество на записа"
    if not samples:
        return result(name, ATTENTION, "Записът е празен.")
    cells = [v for s in samples for v in s["values"].values()]
    missing = 100.0 * sum(v is None for v in cells) / max(1, len(cells))
    gaps = [b["t"] - a["t"] for a, b in zip(samples, samples[1:]) if b["t"] - a["t"] > GAP]
    if missing > 5 or gaps:
        return result(name, ATTENTION, f"Липсващи стойности: {missing:.0f}%, прекъсвания: {len(gaps)}. "
                      "Останалите резултати са по-малко надеждни.")
    return result(name, OK, f"Измервания: {len(samples)}, без прекъсвания.")
