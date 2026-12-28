"""Timed recording. It runs here and not in the page, because browsers slow down background tabs."""
import threading
import time

from ddt4velsatis.link.adapter import AdapterLost


class Busy(Exception):
    """A recording is already running."""


class Recorder:
    def __init__(self, store, interval=1.0):
        self.store, self.interval = store, interval
        self.latest = None
        self.last = None
        self._state = {}
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @property
    def active(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, vehicle, seconds, mode, scenario=None):
        with self._lock:
            if self.active:
                raise Busy("Вече има започнат запис")
            self._stop.clear()
            self.latest = None
            self._state = {"phase": "starting", "elapsed": 0, "planned": seconds}
            self._thread = threading.Thread(target=self._run, args=(vehicle, seconds, mode, scenario), daemon=True)
            self._thread.start()

    def stop(self, wait=False):
        self._stop.set()
        if wait and self._thread is not None:
            self._thread.join(timeout=30)

    def status(self):
        return {"recording": dict(self._state) if self.active else None, "last": self.last}

    def _run(self, vehicle, seconds, mode, scenario):
        log_id = None
        try:
            log_id = self.store.create(mode=mode, scenario=scenario, planned=seconds,
                                       health=vehicle.health_check())
            began = time.monotonic()
            due, reason = began, "finished"
            self._state["phase"] = "recording"
            while True:
                elapsed = time.monotonic() - began
                if elapsed >= seconds:
                    self._state["elapsed"] = seconds
                    break
                live = vehicle.read_live()
                self.latest = live
                self._state["elapsed"] = elapsed
                self.store.append(log_id, {"type": "sample", "t": round(elapsed, 2), "values": live["values"]})
                # A slow car skips beats instead of falling further and further behind
                due = max(due + self.interval, time.monotonic())
                if self._stop.wait(min(due, began + seconds) - time.monotonic()):
                    reason = "stopped"
                    break
            self._state["phase"] = "finishing"
            self.store.append(log_id, {"type": "end", "reason": reason, "health": vehicle.health_check()})
            self._end(log_id, reason)
        except AdapterLost as error:
            if log_id is not None:
                self.store.append(log_id, {"type": "end", "reason": "lost", "health": None})
            self._end(log_id, "lost", f"{error}. Записаното дотук е запазено." if log_id else str(error))
        except Exception as error:  # noqa: BLE001 - the page must learn about any failure, whatever it is
            print("Recording error:", repr(error))
            self._end(log_id, "error", f"Записът прекъсна преждевременно: {error}")

    def _end(self, log_id, reason, error=None):
        """What the page tells the user. The time of the end distinguishes one recording from the next."""
        self.last = {"id": log_id, "reason": reason, "error": error, "ended": time.time(),
                     "elapsed": self._state["elapsed"], "planned": self._state["planned"]}
