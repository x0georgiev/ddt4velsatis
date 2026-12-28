"""Where the app keeps its files."""
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2]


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
