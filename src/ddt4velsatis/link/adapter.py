"""An ELM327-type adapter on a serial port (USB or Bluetooth) or on WiFi."""
import ipaddress
import re
import socket
import threading
import time

from ddt4velsatis.link.readonly import ALLOWED_REQUESTS, RequestBlocked

SPEEDS = (38400, 115200, 9600, 230400, 57600, 500000)
IDENTITY = re.compile(r"ELM|OBD|STN|LINK|VGATE|ICAR|ELS27", re.IGNORECASE)

# Everything that may be sent. The adapter's own settings, then the few fixed messages that open and close a session
SETTINGS = {"ATZ", "ATI", "AT@1", "ATRV", "ATPC", "ATWS", "ATE1", "ATS1", "ATL1", "ATD1", "ATSW96", "ATIB10",
            "ATSTFF", "ATAT0", "ATAT1", "ATH0", "ATAL", "ATSP4", "ATSP5", "ATFI", "ATSI"}
WITH_ADDRESS = re.compile(r"ATSH81[0-9A-F]{2}F1|ATWM81[0-9A-F]{2}F13E|ATIIA[0-9A-F]{2}")
SESSION = {"81", "82", "10C0"}
REQUESTS = set().union(*ALLOWED_REQUESTS.values())


class AdapterLost(Exception):
    """The adapter is gone or silent. Not an EcuError: nothing else can be read until it is back."""


class SocketPort:
    """A WiFi adapter, used like a serial port."""

    def __init__(self, host, port):
        self._socket = socket.create_connection((host, port), timeout=5)
        self._socket.settimeout(0.05)

    def read(self, size):
        try:
            data = self._socket.recv(size)
        except socket.timeout:
            return b""
        if not data:
            raise OSError("closed by the adapter")
        return data

    def reset_input_buffer(self):
        self._socket.settimeout(0)
        try:
            while self._socket.recv(4096):
                pass
        except BlockingIOError:
            pass
        self._socket.settimeout(0.05)

    def write(self, data):
        self._socket.settimeout(5)
        self._socket.sendall(data)
        self._socket.settimeout(0.05)

    def close(self):
        self._socket.close()


def wifi_address(text):
    """(host, port) for an address such as 192.168.0.10:35000 on the local network, otherwise None."""
    host, _, port = text.partition(":")
    try:
        if ipaddress.IPv4Address(host).is_private and 0 < int(port) < 65536:
            return host, int(port)
    except ValueError:
        pass
    return None


def list_ports():
    # Only a real connection needs pyserial
    from serial.tools import list_ports as serial_ports

    found = []
    for port in sorted(serial_ports.comports()):
        text = (port.description or "").replace(f"({port.device})", "").strip()
        # The port first: Windows gives one Bluetooth adapter two ports with the same description
        found.append({"address": port.device, "name": port.device if text in ("", "n/a") else f"{port.device} – {text}"})
    return found


def open_port(address):
    """Raises OSError if it cannot be opened (serial errors are OSErrors too)."""
    wifi = wifi_address(address)
    if wifi:
        return SocketPort(*wifi)
    import serial
    return serial.Serial(address, SPEEDS[0], timeout=0.05, write_timeout=3)


class Adapter:
    def __init__(self, port, log=lambda line: None):
        self._port, self._log = port, log
        self._lock = threading.Lock()
        self.last_used = time.monotonic()

    def send(self, command, timeout=6.0):
        """Send one command and return the lines of the answer, without the echo."""
        command = command.replace(" ", "").upper()
        if not (command in SETTINGS or command in SESSION or command in REQUESTS or WITH_ADDRESS.fullmatch(command)):
            raise RequestBlocked(f"{command} не е разрешена команда")
        with self._lock:
            began = time.monotonic()
            try:
                self._port.reset_input_buffer()
                self._port.write(command.encode("ascii") + b"\r")
                answer = self._until_prompt(began + timeout)
            except OSError as error:
                self._log(f"{command} ! {error}")
                raise AdapterLost("Адаптерът е изключен")
            self.last_used = time.monotonic()
            text = answer.decode("ascii", errors="ignore").replace("\0", "")
            lines = [line.strip() for line in re.split(r"[\r\n>]", text)]
            lines = [line for line in lines if line and line.replace(" ", "").upper() != command]  # without the echo
            self._log(f"{command} > {' | '.join(lines)} [{(self.last_used - began) * 1000:.0f} ms]")
        if b">" not in answer:
            raise AdapterLost("Адаптерът не отговаря")
        return lines

    def _until_prompt(self, deadline):
        answer = b""
        while b">" not in answer and time.monotonic() < deadline:
            chunk = self._port.read(1)
            if chunk:
                answer += chunk
            else:
                time.sleep(0.002)
        return answer

    def find(self, preferred=None, timeout=1.5):
        """Find the speed at which the adapter answers. Returns (its name, the speed or None for WiFi)."""
        speeds = [None]
        if hasattr(self._port, "baudrate"):
            speeds = list(dict.fromkeys(([preferred] if preferred in SPEEDS else []) + list(SPEEDS)))
        for speed in speeds:
            if speed:
                try:
                    self._port.baudrate = speed
                except (OSError, ValueError):
                    continue
            # The first answer can be spoiled by what a wrong speed left behind
            for command in ("ATI", "ATI", "AT@1"):
                try:
                    name = next((line for line in self.send(command, timeout) if IDENTITY.search(line)), None)
                except AdapterLost as error:
                    if isinstance(error.__context__, OSError):
                        raise
                    break  # no prompt at this speed
                if name:
                    self.send("ATZ")
                    return name, speed
        return None, None

    def voltage(self):
        """Battery voltage at the socket, or None if the adapter cannot measure it."""
        for line in self.send("ATRV"):
            match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*V?", line, re.IGNORECASE)
            if match:
                return float(match.group(1))
        return None

    def close(self):
        try:
            self._port.close()
        except OSError:
            pass
