"""KWP2000 over the K-line: how the control units of this car are reached.

The order of the commands comes from ELM.init_iso and ELM.set_iso_addr of DDT4All, by Cedric Paille and
contributors (GPL-3.0-or-later). Rewritten in 2026 for this one protocol.
"""
import re
import time

from ddt4velsatis.link.readonly import NoAnswer

HEX = re.compile(r"(?:[0-9A-F]{2})+")
SILENT_UNIT, SILENT_REQUEST = 5, 30  # seconds before trying again


class KLine:
    """A transport: request(address, hex text) -> hex text."""

    def __init__(self, adapter):
        self.adapter = adapter
        self.address = None  # the control unit with an open session
        self._skip = {}      # what did not answer -> when to try it again

    def request(self, address, command):
        for silent in (address, (address, command)):
            if time.monotonic() < self._skip.get(silent, 0):
                raise NoAnswer("Няма отговор")
        fresh = self.address != address
        if fresh:
            self.select(address)
        reply = self._ask(command)
        if reply is None and not fresh:
            # The session may have ended: open it once more
            self.select(address)
            reply = self._ask(command)
        if reply is None:
            self._skip[address, command] = time.monotonic() + SILENT_REQUEST
            raise NoAnswer("Няма отговор")
        return reply

    def select(self, address):
        """Open a session with a control unit."""
        send, was_open = self.adapter.send, self.address is not None
        self.address = None
        for command in ("ATWS", "ATE1", "ATS1", "ATL1", "ATD1"):
            send(command)
        if was_open:
            send("82")                          # end the previous session
        for command in (f"ATSH81{address}F1",
                        "ATSW96",               # keep the session alive every 3 seconds
                        f"ATWM81{address}F13E",
                        "ATIB10",               # 10400 baud
                        "ATSTFF",               # wait up to a second for a reply
                        "ATAT0", "ATH0", "ATAL"):
            send(command)
        answered = self._init("ATSP5", "ATFI")
        if answered is None:
            # Some adapters fail when a fast init is the first thing on the line. After a slow one,
            # even a failed one, the next fast init works (DDT4All issue #1969)
            answered = self._init("ATSP4", f"ATIIA{address}", "ATSI") or self._init("ATSP5", "ATFI")
        send("ATAT1")
        if not answered:
            self._skip[address] = time.monotonic() + SILENT_UNIT
            raise NoAnswer("Управляващият блок не отговаря")
        send("81")
        send("10C0")                            # diagnostic session; a refusal does not prevent reading
        self.address = address

    def _init(self, *commands):
        """True if the control unit answered, None after an error on the line, False for anything else."""
        answer = ""
        for command in commands:
            answer = " ".join(self.adapter.send(command, 10)).upper()
        return True if "OK" in answer else None if "ERROR" in answer else False

    def _ask(self, command):
        """The reply as hex text, or None. "Please wait" replies (7F .. 78) come before the real one."""
        lines = [line.replace(" ", "").upper() for line in self.adapter.send(command)]
        reply = "".join(line for line in lines if HEX.fullmatch(line) and not re.fullmatch(r"7F..78", line))
        return reply or None
