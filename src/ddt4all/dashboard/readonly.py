"""The only path from the dashboard to a car: an exact list of read requests.

DDT4All's own non-expert mode allows whole services, including 14 (clear faults).
Here every request must match an (ECU address, bytes) pair listed below.
"""
import threading

ALLOWED_REQUESTS = {
    "7A": frozenset({"2181", "17FF00", "21A9", "21AA", "21AB", "21B0", "21B2", "21B4",
                     "21A0", "21AC", "21B3", "21DA00", "21DAFF"}),
    "01": frozenset({"17FF00", "21C0"}),
    "2C": frozenset({"17FF00"}),
    "26": frozenset({"2194"}),
}


class RequestBlocked(Exception):
    """The request is not on the read-only list. It was not sent."""


class EcuError(Exception):
    """The ECU did not answer, refused, or sent something unusable."""


class ReadOnlyLink:
    """Wraps a transport: any object with request(address, hex_string) -> hex_string."""

    def __init__(self, transport):
        self._transport = transport
        self._lock = threading.Lock()

    def request(self, address, command):
        if command not in ALLOWED_REQUESTS.get(address, ()):
            raise RequestBlocked("%s към блок %s не е разрешена заявка за четене" % (command, address))
        with self._lock:
            reply = self._transport.request(address, command)
        reply = (reply or "").replace(" ", "").upper()
        try:
            data = bytes.fromhex(reply)
        except ValueError:
            raise EcuError("Нечетим отговор")
        if not data:
            raise EcuError("Няма отговор")
        if data[0] == 0x7F:
            raise EcuError("Управляващият блок отказа заявката")
        if data[0] != int(command[:2], 16) + 0x40:
            raise EcuError("Неочакван отговор")
        # Service 21 echoes the identifier: a stale reply to another frame must not be decoded
        if command.startswith("21") and (len(data) < 2 or data[1] != int(command[2:4], 16)):
            raise EcuError("Отговор на друга заявка")
        return reply
