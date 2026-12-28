"""A simulated ELM327 with control units behind it. Stands in for serial.Serial."""


class FakeAdapter:
    def __init__(self, units=None, fast=(), slow=(), identity="ELM327 v1.5"):
        self.units = units or {}             # address -> {request: reply as printed by the adapter}
        self.fast, self.slow = list(fast), list(slow)  # scripted answers to AT FI / AT SI, then normal ones
        self.identity = identity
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
        chunk, self._out = self._out[:size], self._out[size:]
        return chunk

    def write(self, data):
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
        self._out = b""

    def reset_output_buffer(self):
        pass

    def close(self):
        pass

    def answer(self, command):
        if not command:
            return ""
        if command in ("ATZ", "ATI"):
            self.echo = self.echo or command == "ATZ"
            return self.identity
        if command == "ATRV":
            return "12.4V"
        if command in ("ATE0", "ATE1"):
            self.echo = command == "ATE1"
        if command.startswith("ATSH81"):
            self.address = command[6:8]
        if command in ("ATFI", "ATSI"):
            script = self.fast if command == "ATFI" else self.slow
            if script:
                return script.pop(0)
            return "BUS INIT: OK" if self.address in self.units else "BUS INIT: ...ERROR"
        if command.startswith(("AT", "ST")):
            return "OK"
        unit = self.units.get(self.address)
        if unit is None:
            return "NO DATA"
        default = {"81": "C1 EF 8F", "82": "C2", "10C0": "50 C0"}
        return unit.get(command, default.get(command, "7F %s 11" % command[:2]))
