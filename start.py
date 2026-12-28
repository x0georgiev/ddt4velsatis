"""Prepare what the app needs the first time, then start it. start.bat runs this on Windows.

Uses only what comes with Python: at this point nothing is installed yet.
"""
import io
import os
import subprocess
import sys
import venv
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
ENVIRONMENT = FOLDER / "environment"
NEEDS = "pyserial>=3.5,<4"  # the same as in pyproject.toml


def environment_python():
    return ENVIRONMENT / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def is_ready():
    try:
        return subprocess.run([str(environment_python()), "-c", "import serial"],
                              check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except OSError:  # missing, or copied from another computer
        return False


def prepare():
    print("First start: getting ready, about a minute. This needs the internet.", flush=True)
    try:
        venv.create(ENVIRONMENT, clear=True, with_pip=True)
        subprocess.run([str(environment_python()), "-m", "pip", "install", "--quiet",
                        "--disable-pip-version-check", NEEDS], check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Getting ready failed. Check the internet connection and try again.\n{error}")


def main():
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    if sys.version_info < (3, 8):  # noqa: UP036 - whoever starts this may have an older Python
        sys.exit("Python 3.8 or later is needed: https://www.python.org/downloads/")
    if not is_ready():
        prepare()
    variables = {**os.environ, "PYTHONPATH": str(FOLDER), "PYTHONDONTWRITEBYTECODE": "1"}
    app = subprocess.Popen([str(environment_python()), "-m", "ddt4velsatis", *sys.argv[1:]], cwd=str(FOLDER), env=variables)
    while True:
        try:
            return app.wait()
        except KeyboardInterrupt:
            pass  # Ctrl+C reaches the app too: let it save and close


if __name__ == "__main__":
    sys.exit(main())
