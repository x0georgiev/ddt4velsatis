"""A simulated ELM327 with control units behind it. Stands in for serial.Serial."""
from ddt4velsatis.link.demo import IDENTITIES


class FakeAdapter:
    def __init__(self, units=None, fast=(), slow=(), identity="ELM327 v1.5", car=None, speed=38400, voltage="12.4V"):
        self.units = units or {}             # address -> {request: reply as printed by the adapter}
        self.fast, self.slow = list(fast), list(slow)  # scripted answers to AT FI / AT SI, then normal ones
        self.identity = identity
        self.car = car                       # optional: request(address, command) -> hex, used instead of units
        self.speed, self.baudrate = speed, 38400  # it only understands its own speed
        self.voltage = voltage
        self.unplugged = self.ignition_off = self.silent = False
        self.closed = False
        self.sent = []                       # every command received, without spaces
        self.address = None
        self.echo = True
        self._out = b""
        self._line = b""

    # What pyserial offers and the code uses
    @property
    def in_waiting(self):
        return len(self._out)

    def read(self, size=1):
        self._check()
        chunk, self._out = self._out[:size], self._out[size:]
        return chunk

    def _check(self):
        if self.unplugged or self.closed:
            raise OSError("device disconnected")

    def write(self, data):
        self._check()
        if self.silent:
            return len(data)
        if self.baudrate != self.speed:
            self._out += b"\xfe\x80"
            return len(data)
        self._line += data
        while b"\r" in self._line:
            line, self._line = self._line.split(b"\r", 1)
            command = line.decode("ascii").replace(" ", "").upper()
            echo = line + b"\r" if self.echo else b""
            if command:
                self.sent.append(command)
            self._out += echo + self.answer(command).encode("ascii") + b"\r\r>"
        return len(data)

    def reset_input_buffer(self):
        self._check()
        self._out = b""

    def reset_output_buffer(self):
        pass

    def close(self):
        self.closed = True

    def answer(self, command):
        if not command:
            return ""
        if command in ("ATZ", "ATI"):
            self.echo = self.echo or command == "ATZ"
            return self.identity
        if command == "ATRV":
            return self.voltage
        if command in ("ATE0", "ATE1"):
            self.echo = command == "ATE1"
        if command.startswith("ATSH81"):
            self.address = command[6:8]
        if command in ("ATFI", "ATSI"):
            script = self.fast if command == "ATFI" else self.slow
            if script:
                return script.pop(0)
            return "BUS INIT: OK" if self._reachable() else "BUS INIT: ...ERROR"
        if command.startswith(("AT", "ST")):
            return "OK"
        if not self._reachable():
            return "NO DATA"
        unit = self.units.get(self.address, {})
        default = {"81": "C1 EF 8F", "82": "C2", "10C0": "50 C0"}
        if self.car and command not in default:
            return bytes.fromhex(self.car.request(self.address, command)).hex(" ").upper()
        return unit.get(command, default.get(command, f"7F {command[:2]} 11"))

    def _reachable(self):
        return not self.ignition_off and (self.address in self.units or
                                          self.car is not None and self.address in IDENTITIES)
