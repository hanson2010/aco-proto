"""Reading the text format of Prometheus and OpenMetrics. An address is name{label="value"}."""
import re

from . import web
from .answers import BadAnswer

NAME, KIND, NUMBERS = "Prometheus", "http", 256
LABEL = r'[a-zA-Z_][a-zA-Z0-9_]*="(?:[^"\\\n]|\\.)*"'
SAMPLE = re.compile(rf"([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{{((?:{LABEL})(?:,{LABEL})*)?,?\}})?")
ACCEPT = "application/openmetrics-text;version=1.0.0,text/plain;version=0.0.4;q=0.5"
only_reads = web.only_reads


def _sample(text):
    """(name, labels) and what follows, or None."""
    found = SAMPLE.match(text)
    if not found:
        return None
    labels = frozenset(re.findall(LABEL, found[2] or ""))
    return (found[1], labels), text[found.end():]


def cells(point):
    found = _sample(str(point.get("address")))
    return [found[0]] if found and not found[1] and "form" not in point else None


def questions(points):
    return [(None, points)]


def place(table, exchange):
    return web.place(table)


def frame(number, place, request):
    return web.frame(place, place["path"], ACCEPT)


def values(answer, sent, points):
    """A point fits the sample that has all its labels. If several have them, it has no value."""
    samples = {}
    try:
        for line in web.body(answer).decode("utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                (name, labels), rest = _sample(line)
                samples.setdefault(name, []).append((labels, float(rest.split()[0])))
    except (TypeError, ValueError, IndexError):
        raise BadAnswer() from None
    found = []
    for point in points:
        name, labels = cells(point)[0]
        fitting = [value for other, value in samples.get(name, ()) if labels <= other]
        found.append(fitting[0] if len(fitting) == 1 else None)
    return found
