"""Timed recording. It runs here and not in the page, because browsers slow down background tabs."""
import threading
import time


class Busy(Exception):
    """A recording is already running."""


class Recorder:
    def __init__(self, vehicle, store, interval=1.0):
        self.vehicle, self.store, self.interval = vehicle, store, interval
        self.latest = None
        self.last = None
        self._state = None
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @property
    def active(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, seconds, mode, scenario):
        with self._lock:
            if self.active:
                raise Busy("Вече има започнат запис")
            self._stop.clear()
            self.latest = None
            self._state = {"phase": "starting", "elapsed": 0, "planned": seconds}
            self._thread = threading.Thread(target=self._run, args=(seconds, mode, scenario), daemon=True)
            self._thread.start()

    def stop(self, wait=False):
        self._stop.set()
        if wait and self._thread is not None:
            self._thread.join(timeout=30)

    def status(self):
        return {"recording": dict(self._state) if self.active else None, "last": self.last}

    def _run(self, seconds, mode, scenario):
        log_id = None
        try:
            log_id = self.store.create(mode=mode, scenario=scenario, planned=seconds,
                                       health=self.vehicle.health_check())
            began = time.monotonic()
            due, reason = began, "finished"
            self._state["phase"] = "recording"
            while True:
                elapsed = time.monotonic() - began
                if elapsed >= seconds:
                    break
                live = self.vehicle.read_live()
                self.latest = live
                self._state["elapsed"] = elapsed
                self.store.append(log_id, {"type": "sample", "t": round(elapsed, 2), "values": live["values"]})
                # A slow car skips beats instead of falling further and further behind
                due = max(due + self.interval, time.monotonic())
                if self._stop.wait(min(due, began + seconds) - time.monotonic()):
                    reason = "stopped"
                    break
            self._state["phase"] = "finishing"
            self.store.append(log_id, {"type": "end", "reason": reason, "health": self.vehicle.health_check()})
            self.last = {"id": log_id, "error": None}
        except Exception as error:  # the page must learn about any failure, whatever it is
            print("Грешка при записа:", repr(error))
            self.last = {"id": log_id, "error": "Записът прекъсна преждевременно: %s" % error}
