"""The only path from the app to a car: an exact list of read requests.

DDT4All's own non-expert mode allows whole services, including 14 (clear faults).
Here every request must match an (ECU address, bytes) pair listed below.

Only service 17 (read faults) and service 21 (read stored or live data) appear, and no request that needs
a parameter. Three reads of the UCH are left out on purpose: 21A2, 21DC and 21F2 return the after-sales
code and immobiliser data, which must not end up on a page or in a log.
"""
import threading

FAULTS = "17FF00"


def _reads(identifiers, *others):
    return frozenset({"21" + identifier for identifier in identifiers.split()} | set(others))


ALLOWED_REQUESTS = {
    "7A": _reads("80 81 82 A0 A5 A6 A7 A8 A9 AA AB AC AD AE AF B0 B1 B2 B3 B4 B5 BD C7 DD",
                 FAULTS, "21DA00", "21DAFF"),
    "01": _reads("80 81 82 94 B1 C0 C1 C2 C3 FB", FAULTS),
    "2C": _reads("80 81 82 85 88 89 8A B1 B2 C1", FAULTS),
    "26": _reads("80 81 82 90 94 95 96 98 D8 D9 DA DB DD DE DF"),
    "29": _reads("80 81 82 A0 C0 C1 C2"),
    "51": _reads("80 81 82 C0 C1"),
    "08": _reads("80 95 96 98 D8 D9 DA DD DE"),
    "0D": _reads("80 81 82 90 91 92 95 97 99 9A 9B 9C 9E AC AD AE AF D0 D1 F1", FAULTS),
    "6E": _reads("80 81 82 90", FAULTS),
    "07": _reads("80 81 C0 C1 D2", FAULTS),
    "0E": _reads("71 72 80 81 90 91 92 93 94 95 96 97 D0 D1 E0 E3", FAULTS),
    "0B": _reads("80 81 82 94 A0 A1 A2 C0 C1 C2 C3 C4 C5 C6 CA CB CD FD", FAULTS),
    "1A": _reads("80 A1", FAULTS),
}


class RequestBlocked(Exception):
    """The request is not on the read-only list. It was not sent."""


class EcuError(Exception):
    """The ECU did not answer, refused, or sent something unusable."""


class NoAnswer(EcuError):
    """Silence: the ECU may not be fitted, or does not know this request."""


class ReadOnlyLink:
    """Wraps a transport: any object with request(address, hex_string) -> hex_string."""

    def __init__(self, transport):
        self._transport = transport
        self._lock = threading.Lock()

    def request(self, address, command):
        if command not in ALLOWED_REQUESTS.get(address, ()):
            raise RequestBlocked(f"{command} към блок {address} не е разрешена заявка за четене")
        with self._lock:
            reply = self._transport.request(address, command)
        reply = (reply or "").replace(" ", "").upper()
        try:
            data = bytes.fromhex(reply)
        except ValueError:
            raise EcuError("Нечетим отговор")
        if not data:
            raise NoAnswer("Няма отговор")
        if data[0] == 0x7F:
            raise EcuError("Управляващият блок отказа заявката")
        if data[0] != int(command[:2], 16) + 0x40:
            raise EcuError("Неочакван отговор")
        # Service 21 echoes the identifier: a stale reply to another frame must not be decoded
        if command.startswith("21") and (len(data) < 2 or data[1] != int(command[2:4], 16)):
            raise EcuError("Отговор на друга заявка")
        return reply
