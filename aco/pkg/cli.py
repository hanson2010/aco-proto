"""Output and argument reading for the command line, in the chosen language."""
import argparse
import json
import os
from contextlib import contextmanager
from pathlib import Path

from . import times
from .errors import Refused, problem
from .files import read_json

ROOT = Path(__file__).resolve().parents[2]
DATABASE = Path(os.environ["ACO_DB"]) if os.environ.get("ACO_DB") else ROOT / "data" / "aco.db"

# Texts of argparse, their keys, and how argparse writes the values into them.
ARGPARSE = {
    "usage: ": ("args.usage", {}),
    "positional arguments": ("args.positionals", {}),
    "options": ("args.options", {}),
    "show this help message and exit": ("args.help", {}),
    "%(heading)s:": ("args.heading", {"heading": "%(heading)s"}),
    "%(prog)s: error: %(message)s\n": ("args.prefix", {"prog": "%(prog)s", "message": "%(message)s\n"}),
    "argument %(argument_name)s: %(message)s":
        ("args.argument", {"argument_name": "%(argument_name)s", "message": "%(message)s"}),
    "the following arguments are required: %s": ("args.required", {"names": "%s"}),
    "one of the arguments %s is required": ("args.required", {"names": "%s"}),
    "unrecognized arguments: %s": ("args.unrecognized", {"names": "%s"}),
    "invalid choice: %(value)r (choose from %(choices)s)":
        ("args.choice", {"value": "%(value)s", "choices": "%(choices)s"}),
    "invalid %(type)s value: %(value)r": ("args.type", {"value": "%(value)s"}),
    "ignored explicit argument %r": ("args.type", {"value": "%s"}),
    "expected one argument": ("args.one_value", {}),
    "expected at least one argument": ("args.some_values", {}),
    "not allowed with argument %s": ("args.not_allowed", {"name": "%s"}),
    "ambiguous option: %(option)s could match %(matches)s":
        ("args.ambiguous", {"option": "%(option)s", "matches": "%(matches)s"}),
}


@contextmanager
def argparse_in(t):
    """argparse takes its texts from a module-level function, which is replaced meanwhile."""
    def translate(text):
        if text not in ARGPARSE:
            return text
        key, values = ARGPARSE[text]
        translated = t.template(key).replace("%", "%%")
        for name, value in values.items():
            translated = translated.replace("{{" + name + "}}", value)
        return translated

    original = argparse._
    argparse._ = translate
    try:
        yield
    finally:
        argparse._ = original


def add_command(commands, common, t, name, run):
    """Every command can be run under another name than that of the person at this computer."""
    added = commands.add_parser(name, help=t(f"help.{name}"), description=t(f"help.{name}"), parents=[common])
    added.add_argument("--db", metavar="FILE", default=DATABASE, help=t("help.option_db"))
    added.add_argument("--catalogue", metavar="FOLDER", default=ROOT / "catalogue", help=t("help.option_catalogue"))
    added.add_argument("--by", metavar="NAME", help=t("help.option_by"))
    added.set_defaults(run=run, run_name=name)
    return added


def amount(t, value, unit):
    """A measured value with its unit. Plain counts have none."""
    value = round(value, 2)
    text = t.format(int(value) if value == int(value) else value)
    return text if unit == "count" else f"{text} {unit}"


def airport_zone(catalogue):
    """For commands that need nothing else from the catalogue. Faults in the file are reported by the graph."""
    content = read_json(Path(catalogue) / "settings.json", [])
    return times.zone(content.get("utc_offset")) if isinstance(content, dict) else None


def moment(text, zone, default=None):
    """The seconds of a time that a person entered, in the zone of the airport if it names none."""
    if text is None:
        return default
    at = times.parse(text)
    if at is None:
        raise Refused(problem("refused.bad_time", value=text))
    return int((at if at.tzinfo else at.replace(tzinfo=zone)).timestamp())


def wished_language(arguments):
    """The value of --lang, needed before the arguments are read, because help is translated too."""
    for number, argument in enumerate(arguments):
        if argument == "--lang" and number + 1 < len(arguments):
            return arguments[number + 1]
        if argument.startswith("--lang="):
            return argument.removeprefix("--lang=")
    return None


class Screen:
    """Shows results as text for people or, with --json, as data for programs."""

    def __init__(self, t, out, as_json=False):
        self.t, self.out, self.as_json, self.zone = t, out, as_json, None

    def time(self, text):
        """A stored time in the zone of the airport."""
        return times.parse(text).astimezone(self.zone)

    def data(self, value):
        print(json.dumps(value, ensure_ascii=False, indent=2), file=self.out)

    def text(self, key, indent=0, **values):
        self.line(self.t(key, **values), indent)

    def line(self, text, indent=0):
        print("  " * indent + text, file=self.out)

    def refused(self, problems):
        if self.as_json:
            self.data({"refused": [{"key": key, "values": values} for key, values in problems]})
            return
        self.text("refused.title", count=len(problems))
        for key, values in problems:
            self.text(key, indent=1, **values)


class Lines(Screen):
    """Keeps the results instead of writing them: (level, text) of every line, or the data."""

    def __init__(self, t, as_json=False):
        super().__init__(t, None, as_json)
        self.found = []

    def data(self, value):
        self.found = value

    def line(self, text, indent=0):
        self.found.append((indent, text))
