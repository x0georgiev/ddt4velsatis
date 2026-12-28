"""Recorded logs: one JSON-lines file each, on this computer only.

Every reading is written as it arrives, so an interrupted recording keeps what it had.
"""
import json
import re
from datetime import datetime
from pathlib import Path

ID = re.compile(r"^\d{8}-\d{6}-\d{6}$")


class LogStore:
    def __init__(self, folder):
        self.folder = Path(folder)

    def create(self, **details):
        now = datetime.now()
        log_id = now.strftime("%Y%m%d-%H%M%S-%f")
        self.folder.mkdir(parents=True, exist_ok=True)
        self.append(log_id, {"type": "start", "started": now.isoformat(timespec="seconds"), **details})
        return log_id

    def append(self, log_id, entry):
        with open(self.folder / (log_id + ".jsonl"), "a", encoding="utf-8") as out:
            out.write(json.dumps(entry) + "\n")

    def load(self, log_id):
        if not ID.match(log_id):
            raise KeyError(log_id)
        try:
            lines = (self.folder / (log_id + ".jsonl")).read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            raise KeyError(log_id)
        entries = []
        for line in lines:
            try:
                entries.append(json.loads(line))
            except ValueError:
                break  # cut off while writing: keep everything before it
        if not entries or entries[0].get("type") != "start":
            raise ValueError("Файлът не е запис")
        start, end = entries[0], entries[-1] if entries[-1].get("type") == "end" else {}
        return {
            "id": log_id, "started": start["started"], "mode": start["mode"], "scenario": start["scenario"],
            "planned": start["planned"], "reason": end.get("reason", "interrupted"),
            "health_start": start.get("health"), "health_end": end.get("health"),
            "samples": [{"t": e["t"], "values": e["values"]} for e in entries if e.get("type") == "sample"],
        }

    def all(self):
        for path in sorted(self.folder.glob("*.jsonl"), reverse=True):
            try:
                yield self.load(path.stem)
            except (KeyError, ValueError, TypeError, AttributeError):
                print("Skipped an unreadable recording:", path)
