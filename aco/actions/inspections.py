"""Regular inspections by people: which are due, which were recorded and which were missed."""
import datetime
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_text, read_json

DAY, MINUTES = 86400, 1440


def read_inspections(catalogue):
    """Every kind of inspection: name, resources, and how often a day. Equal parts of the day have to fit whole minutes."""
    problems = []
    content = read_json(Path(catalogue) / "inspections.json", problems)
    found = content.get("inspections") if isinstance(content, dict) else None
    if not problems and not (isinstance(found, list) and all(isinstance(item, dict) for item in found)):
        found, problems = [], [problem("refused.bad_type_file", file="inspections.json", item="inspections")]
    for item in found or ():
        named, often = item.get("resources"), item.get("per_day")
        checks = {"name": is_text(item.get("name")),
                  "resources": isinstance(named, list) and bool(named) and all(isinstance(one, str) for one in named),
                  "per_day": isinstance(often, int) and 0 < often <= MINUTES and MINUTES % often == 0}
        problems += [problem("refused.bad_type_file", file="inspections.json", item=name)
                     for name, right in checks.items() if not right]
    if problems:
        raise Refused(*problems)
    return found


def parts(per_day, started, now, zone):
    """(start, end) of every part of the days since the run began, up to the present one. The first is a full one."""
    length = DAY // per_day
    midnight = datetime.datetime.fromtimestamp(started, zone).replace(hour=0, minute=0, second=0, microsecond=0)
    at = round(midnight.timestamp())
    while at < started:
        at += length
    found = [(at, at + length)]
    while found[-1][1] <= now:
        found.append((found[-1][1], found[-1][1] + length))
    return found


def state(per_day, started, now, zone, done):
    """The present part, whether it is done, and the parts that were missed. done: times of the recorded inspections."""
    found = parts(per_day, started, now, zone)
    since, until = found[-1]
    inside = [any(begin <= at < end for at in done) for begin, end in found]
    return {"state": "later" if now < since else "done" if inside[-1] else "due", "since": since, "until": until,
            "missed": [part for part, recorded in zip(found[:-1], inside) if not recorded]}
