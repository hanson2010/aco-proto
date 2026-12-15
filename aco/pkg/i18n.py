"""Texts, dates and numbers in the chosen language.

Translation files follow the i18next convention: nested keys, {{name}} placeholders and plural
endings such as _one and _other.
"""
import ctypes
import datetime
import json
import locale
import logging
import os
import re
import sys
from pathlib import Path

from .errors import Refused, problem

LOCALES = Path(__file__).parent.parent / "locales"
FALLBACK = "en"
PLACEHOLDER = re.compile(r"{{(\w+)}}")
PLURAL_RULES = {
    "none": lambda n: "other",
    "one_other": lambda n: "one" if n == 1 else "other",
    "zero_one_other": lambda n: "one" if n in (0, 1) else "other",
}
META = ("name", "plural", "date", "months", "decimal", "group")
log = logging.getLogger("aco.i18n")


def flatten(tree, prefix=""):
    texts = {}
    for key, value in tree.items():
        if isinstance(value, dict):
            texts.update(flatten(value, f"{prefix}{key}."))
        else:
            texts[prefix + key] = value
    return texts


class Language:
    def __init__(self, path):
        self.tag = path.stem
        tree = json.loads(path.read_text(encoding="utf-8"))
        self.meta = tree.pop("_meta", {})
        missing = [name for name in META if name not in self.meta]
        if missing:
            raise ValueError(f"{path}: _meta lacks {', '.join(missing)}")
        if self.meta["plural"] not in PLURAL_RULES:
            raise ValueError(f"{path}: unknown plural rule {self.meta['plural']!r}")
        self.texts = flatten(tree)

    def find(self, key, count=None):
        if count is not None:
            form = PLURAL_RULES[self.meta["plural"]](count)
            if f"{key}_{form}" in self.texts:
                return self.texts[f"{key}_{form}"]
        return self.texts.get(key)


class Translator:
    def __init__(self, tag, locales=LOCALES):
        self.language = Language(Path(locales) / f"{tag}.json")
        self.fallback = self.language if tag == FALLBACK else Language(Path(locales) / f"{FALLBACK}.json")
        self.tag, self.locales = tag, locales
        self.missing = set()

    def in_language(self, tag):
        """The same texts in another language, or in this one when the other is not offered."""
        return self if tag in (None, self.tag) or tag not in offered(self.locales) else Translator(tag, self.locales)

    def __call__(self, key, **values):
        return self._fill(self.template(key, values.get("count")), key, values)

    def texts(self, section):
        """All texts whose keys begin with this section, for programs that fill them in themselves.

        A plural form that this language does not have is left out, so that its general text is used, not the fallback's form."""
        own = self.language.texts
        return {key: self.template(key) for key in self.fallback.texts if key.startswith(section + ".")
                and not (key not in own and key.endswith(("_one", "_other")) and key.rpartition("_")[0] in own)}

    def template(self, key, count=None):
        text = self.language.find(key, count)
        if text is None:
            if key not in self.missing:
                self.missing.add(key)
                log.warning("missing text: %s: %s", self.tag, key)
            text = self.fallback.find(key, count)
        return key if text is None else text

    def _fill(self, text, key, values):
        def value(match):
            if match[1] not in values:
                raise ValueError(f"text {key!r} needs a value for {match[1]!r}")
            return self.format(values[match[1]])
        return PLACEHOLDER.sub(value, text)

    def format(self, value):
        if isinstance(value, datetime.datetime):
            return f"{self._date(value)} {value:%H:%M:%S} {value.tzname()}"
        if isinstance(value, datetime.time):
            return f"{value:%H:%M:%S}"
        if isinstance(value, datetime.date):
            return self._date(value)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            text = f"{value:,}"
            swap = {",": self.language.meta["group"], ".": self.language.meta["decimal"]}
            return "".join(swap.get(char, char) for char in text)
        return self.content(value)

    def _date(self, value):
        meta = self.language.meta
        parts = {"year": value.year, "month": meta["months"][value.month - 1], "day": value.day}
        return PLACEHOLDER.sub(lambda match: str(parts[match[1]]), meta["date"])

    def content(self, value):
        """Text that people maintain: plain, or an object with one text for each language."""
        if not isinstance(value, dict):
            return str(value)
        if self.tag in value:
            return value[self.tag]
        other = value.get(FALLBACK) or next(iter(value.values()), "")
        return self("content.not_translated", text=other)


def offered(locales=LOCALES):
    return sorted(path.stem for path in Path(locales).glob("*.json"))


def match(wish, languages):
    """The offered language for a wish such as zh_TW.UTF-8, or None."""
    tag = (wish or "").split(".")[0].split("@")[0].replace("_", "-").lower()
    if not tag:
        return None
    for language in languages:
        if language.lower() == tag:
            return language
    for language in languages:
        if language.lower().split("-")[0] == tag.split("-")[0]:
            return language
    return None


def system_language():
    if sys.platform != "win32":
        return None
    return locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage())


def choose(wish=None, saved=None, environment=None, system=None, locales=LOCALES):
    languages = offered(locales)
    if wish:
        found = match(wish, languages)
        if not found:
            raise Refused(problem("lang.not_offered", wish=wish, languages=", ".join(languages)))
        return found
    environment = os.environ if environment is None else environment
    wishes = [saved, *(environment.get(name) for name in ("LC_ALL", "LC_MESSAGES", "LANG")), system]
    return next((found for item in wishes if (found := match(item, languages))), FALLBACK)
