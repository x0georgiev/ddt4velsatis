"""What the app is reading: the simulated car or the real one, and every step of getting to the real one."""
import threading
import time
from datetime import datetime

from ddt4velsatis.car.identify import match, read_identity
from ddt4velsatis.car.vehicle import ENGINE, ENGINE_FILES, Vehicle
from ddt4velsatis.link.adapter import Adapter, AdapterLost, open_port
from ddt4velsatis.link.kline import KLine
from ddt4velsatis.link.readonly import EcuError, ReadOnlyLink

STEPS = ("Порт", "Адаптер", "Напрежение на куплунга", "Връзка с блока на двигателя", "Разпознаване на блока", "VIN")
MESSAGES = {
    "none": "Няма връзка с автомобила. Свържете се от страница „Връзка“.",
    "connecting": "Свързването още не е завършило.",
    "lost": "Връзката с автомобила прекъсна. Програмата опитва да я възстанови.",
}


class NotConnected(Exception):
    """There is no car to read, neither real nor simulated."""


class Failed(Exception):
    """A step of the connection did not work. The text says what to check."""


class Connection:
    """States: demo, connecting, connected, lost (trying again), none."""
    idle, retry, probe = 3, 3, 1.5  # seconds

    def __init__(self, ecus, library, demo, settings, log_folder, opener=open_port):
        self.ecus, self.library, self.settings, self.log_folder, self.opener = ecus, library, settings, log_folder, opener
        self.demo = demo
        self._demo_vehicle = Vehicle(ReadOnlyLink(demo), ecus, library)
        self._lock = threading.Lock()
        self._thread, self._stop = None, threading.Event()
        self._reset("demo")

    def _reset(self, state, address=None):
        self.state, self.address, self.adapter_name, self.error = state, address, None, None
        self.steps = [{"name": name, "state": "waiting", "detail": ""} for name in STEPS]
        self._vehicle = self._demo_vehicle if state == "demo" else None

    @property
    def mode(self):
        return "demo" if self.state == "demo" else "car"

    @property
    def vehicle(self):
        vehicle = self._vehicle
        if vehicle is None:
            raise NotConnected(MESSAGES.get(self.state, MESSAGES["connecting"]))
        return vehicle

    def status(self):
        with self._lock:
            return {"state": self.state, "mode": self.mode, "address": self.address, "adapter": self.adapter_name,
                    "error": self.error, "steps": [dict(step) for step in self.steps]}

    def connect(self, address):
        previous = self._thread
        with self._lock:
            self._stop.set()
            self._stop = stop = threading.Event()
            self._reset("connecting", address)
            self._thread = threading.Thread(target=self._run, args=(address, stop, previous), daemon=True)
            self._thread.start()

    def disconnect(self, state="none"):
        with self._lock:
            self._stop.set()
            self._reset(state)

    def close(self):
        """Disconnect and wait until the port is free."""
        self.disconnect()
        if self._thread is not None:
            self._thread.join(timeout=15)

    def _update(self, stop, **changes):
        """Changes by a connection that was already replaced are ignored."""
        with self._lock:
            if stop.is_set():
                return
            for name, value in changes.items():
                setattr(self, name, value)

    def _step(self, stop, number, state, detail=""):
        with self._lock:
            if not stop.is_set():
                self.steps[number].update(state=state, detail=detail)

    def _run(self, address, stop, previous):
        if previous is not None:
            previous.join(timeout=15)  # it may still hold the port
        reached = False
        while not stop.is_set():
            adapter, lost = None, threading.Event()
            for number in range(len(STEPS)):
                self._step(stop, number, "waiting")
            try:
                adapter, vehicle = self._open(address, stop, lost)
                reached = True
                self._update(stop, state="connected", error=None, _vehicle=vehicle)
                self._watch(adapter, stop, lost)
            except (Failed, AdapterLost, EcuError) as error:
                self._update(stop, error=str(error))
            except Exception as error:  # noqa: BLE001 - the page must learn about any failure, whatever it is
                print("Грешка при свързване:", repr(error))
                self._update(stop, error=f"Неочаквана грешка: {error}")
            finally:
                self._update(stop, state="lost" if reached else "none", _vehicle=None)
                if adapter is not None:
                    self._close(adapter)
            if not reached or stop.wait(self.retry):
                return

    def _watch(self, adapter, stop, lost):
        """Until the end of the connection. An idle adapter is asked for the voltage, to notice when it is gone."""
        while not stop.is_set() and not lost.wait(0.2):
            if time.monotonic() - adapter.last_used > self.idle:
                adapter.voltage()

    @staticmethod
    def _close(adapter):
        try:
            adapter.send("ATPC", 2)  # ends the session with the control unit
        except AdapterLost:
            pass
        adapter.close()

    def _log(self, line):
        self.log_folder.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        with open(self.log_folder / f"{now:%Y%m%d}.txt", "a", encoding="utf-8") as out:
            out.write(f"{now:%H:%M:%S.%f} {line}\n")

    def _open(self, address, stop, lost):
        """Go through the steps. Returns the adapter and a vehicle to read from."""
        adapter = None
        number = 0

        def begin(index):
            nonlocal number
            if stop.is_set():
                raise Failed("Прекъснато")
            number = index
            self._step(stop, index, "running")

        def done(detail):
            self._step(stop, number, "ok", detail)

        try:
            begin(0)
            try:
                port = self.opener(address)
            except (OSError, ValueError) as error:
                self._log(f"{address} ! {error}")
                raise Failed("Портът не може да се отвори. Проверете дали адаптерът е включен и дали друга програма не го използва.")
            adapter = Adapter(port, self._log)
            done(address)

            begin(1)
            name, speed = adapter.find(self.settings.get("speed"), self.probe)
            if name is None:
                raise Failed("Портът се отваря, но на него не отговаря ELM адаптер. Опитайте друг порт или изключете и включете адаптера.")
            self._update(stop, adapter_name=name)
            self.settings.save(address=address, speed=speed)
            done(f"{name}, {speed} baud" if speed else name)

            begin(2)
            volts = adapter.voltage()
            done("Адаптерът не го измерва" if volts is None else f"{volts:.1f} V")

            begin(3)
            link = ReadOnlyLink(Watched(KLine(adapter), lost))
            try:
                reply = link.request(ENGINE, "2180")
            except EcuError:
                if volts is not None and volts < 6:
                    raise Failed("Адаптерът работи, но не получава напрежение от автомобила. Проверете дали е добре поставен в куплунга.")
                raise Failed("Адаптерът работи, но блокът на двигателя не отговаря. Включен ли е контактът? "
                             "Ако е включен, адаптерът може да не поддържа K-линия (KWP2000).")
            done("Отговаря")

            begin(4)
            identity = read_identity(reply)
            found = match(self.library.index, ENGINE, identity)
            if found is None or found[0] not in ENGINE_FILES:
                raise Failed(f"Блокът на двигателя не е от познатите за 2.2 dCi ({identity}). "
                             "Данните не се четат, защото стойностите може да са грешни.")
            name, exact = found
            done(f"{self.library.index[name]['ecuname']} ({identity}){'' if exact else ', най-близката позната версия'}")

            begin(5)
            vehicle = Vehicle(link, self.ecus, self.library)
            try:
                done(vehicle.read_vin())
            except EcuError as error:
                self._step(stop, 5, "ok", str(error))
            return adapter, vehicle
        except (Failed, AdapterLost, EcuError):
            self._step(stop, number, "failed")
            if adapter is not None:
                self._close(adapter)
            raise


class Watched:
    """A transport that reports when the adapter is gone."""

    def __init__(self, transport, lost):
        self._transport, self._lost = transport, lost

    def request(self, address, command):
        try:
            return self._transport.request(address, command)
        except AdapterLost:
            self._lost.set()
            raise
