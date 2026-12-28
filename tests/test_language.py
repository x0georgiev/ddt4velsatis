"""Every Bulgarian text that can reach the page must have an English one in web/static/english.js."""
import ast
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from ddt4velsatis.car import labels, value_labels
from ddt4velsatis.car.vehicle import SYSTEMS

PACKAGE = Path(__file__).resolve().parents[1] / "ddt4velsatis"
STATIC = PACKAGE / "web" / "static"
CYRILLIC = re.compile("[а-я]", re.IGNORECASE)
SCRIPT = (STATIC / "english.js").read_text(encoding="utf-8")
ENGLISH = json.loads(SCRIPT[SCRIPT.index("{\n"):SCRIPT.rindex("}") + 1])
EXACT = {text.lower() for text in ENGLISH if "{}" not in text}
TEMPLATES = [re.compile("(.+?)".join(map(re.escape, text.split("{}")))) for text in ENGLISH if "{}" in text]
# Pieces that the code joins into a longer text, which is in the dictionary as a whole
PIECES = {"в", "и още {} пъти", "и още веднъж", ", най-близката позната версия", "Грешка при свързване:", "Грешка при записа:",
          "Оцветено: отбелязано в анализа.", "блок отговаря", "блока отговарят",
          ("Където има зададена стойност, синьото е действителната, а черното – зададената.{} Посочете графика, "
          "за да видите стойностите в този момент, и щракнете за цял екран."),
          "(прекъснат)", "– непозната версия", "в паметта", "сега", "{}{}",
          "Пропуснат е нечетим запис"}  # the last one is only for the log file
SKIPPED = {"__main__.py", "labels.py"}  # texts for the black window; pieces of the names that test_names checks


def covered(text):
    text = text.strip()
    if not CYRILLIC.search(text) or text.lower() in EXACT or text in ENGLISH:
        return True
    return any(found and all(map(covered, found.groups())) for found in (t.fullmatch(text) for t in TEMPLATES))


def python_texts(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    inner = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            inner.update(id(part) for part in node.values)
            yield "".join(str(part.value) if isinstance(part, ast.Constant) else "{}" for part in node.values)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in inner:
            yield node.value


def script_texts(code):
    """The strings of a script, with {} for each ${...}, whose own strings are found too."""
    i = 0
    while i < len(code):
        if code[i] == '"':
            end = re.compile(r'"((?:[^"\\\n]|\\.)*)"').match(code, i)
            if end:
                yield end.group(1)
                i = end.end()
                continue
        if code[i] == "`":
            text, i = "", i + 1
            while code[i] != "`":
                if code.startswith("${", i):
                    start, depth = i + 2, 1
                    i = start
                    while depth:
                        depth += {"{": 1, "}": -1}.get(code[i], 0)
                        i += 1
                    yield from script_texts(code[start:i - 1])
                    text += "{}"
                else:
                    text += code[i]
                    i += 1
            yield text
        i += 1


class PageTexts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.texts = []

    def handle_starttag(self, tag, attrs):
        self.texts += [value for name, value in attrs if name in ("title", "aria-label", "placeholder") and value]

    def handle_data(self, data):
        self.texts.append(data)


def missing(texts):
    return sorted({t for t in texts if t.strip() not in PIECES and not covered(t)})


@pytest.mark.parametrize("path", [p for p in PACKAGE.rglob("*.py") if p.name not in SKIPPED], ids=lambda p: p.name)
def test_program_texts(path):
    assert missing(python_texts(path)) == []


def test_page_texts():
    page = PageTexts()
    page.feed((STATIC / "index.html").read_text(encoding="utf-8"))
    names = {"Български", "Език / Language"}  # the language switcher is the same in both
    assert missing(t for t in page.texts if t not in names) == []
    code = re.sub(r"^\s*//.*$", "", (STATIC / "app.js").read_text(encoding="utf-8"), flags=re.MULTILINE)
    code = re.sub(r"^\s*const quote = .*$", "", code, flags=re.MULTILINE)  # quotes inside a pattern
    texts = list(script_texts(code))
    assert "Четене…" in texts and "Прочетени в {}" in texts  # the search itself works
    assert missing(texts) == []


def test_names():
    tables = [*value_labels.FRAMES.values(), *value_labels.VALUES.values(), value_labels.TEXTS, labels.BULGARIAN]
    assert missing(name for table in tables for name in table.values()) == []
    assert missing(str(part) for system in SYSTEMS for part in system) == []


def test_dictionary():
    for text, english in ENGLISH.items():
        assert english and not CYRILLIC.search(english), text
        assert text.count("{}") == english.count("{}"), text
    assert SCRIPT.count('": "') == len(ENGLISH)  # no text twice
