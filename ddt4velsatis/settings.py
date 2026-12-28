"""Where the app keeps its files, and what it remembers."""
import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]


def data_folder():
    """The project folder when run from a copy of the source, otherwise a folder in the user's home."""
    if (SOURCE / "pyproject.toml").is_file():
        return SOURCE
    return Path.home() / "ddt4velsatis"


def database_places():
    """The first that exists is used. The full DDT4All database works too."""
    return [folder / name for name in ("velsatis.zip", "ecu.zip") for folder in (Path.cwd(), data_folder())]


def recordings_folder():
    return data_folder() / "recordings"


def log_folder():
    """Everything exchanged with the adapter, to find out what went wrong."""
    return data_folder() / "logs"


class Settings:
    """The adapter used last."""

    def __init__(self, path):
        self.path = path

    def _load(self):
        try:
            content = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return content if isinstance(content, dict) else {}

    def get(self, name):
        return self._load().get(name)

    def save(self, **values):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({**self._load(), **values}, indent=1), encoding="utf-8")
