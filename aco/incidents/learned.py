"""Learned detection of wear: a table that says for what is seen whether to wait or to warn. A version never changes."""
import json
import statistics
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, is_text, read_json
from .store import dump
from .wear import HOUR

LOOK = 6 * HOUR  # between two decisions
BLOCK, LEAST_HOURS = 12, 6  # hours of a block, and how many of them need a value
BLOCKS = 5
STEPS = {"worst": (.3, .5, .7, .9, 1.2, 1.6, 2.2), "second": (.15, .3, .5, .8), "growth": (.05, .2, .4, .8)}
CHANGES = ("none", "one_day", "jump", "drift")


def block(hours, end):
    """The median of the 12 hours until end, or None with too few values."""
    values = [hours[hour] for hour in range(end - (BLOCK - 1) * HOUR, end + 1, HOUR) if hour in hours]
    return statistics.median(values) if len(values) >= LEAST_HOURS else None


def seen(changes):
    """What the method sees, as the key of its table. changes: for each metric, the change in the last blocks, the newest
    first, as a multiple of a clear change. None if a value is missing."""
    if any(value is None for change in changes for value in change):
        return None
    level = {tuple(change): min(change[:2]) for change in changes}
    worst = max(level, key=level.get)
    second = sorted((min(change[:2]) for change in changes), reverse=True)[1] if len(changes) > 1 else 0
    found = [sum(value > edge for edge in STEPS[name]) for name, value in (
        ("worst", level[worst]), ("second", second), ("growth", worst[0] - worst[2]))]
    return ",".join(map(str, (*found, sum(worst[place] > worst[place + 1] for place in range(BLOCKS - 1)))))


def read_learned(folder, types):
    """The settings for learning and for the advice on repairs."""
    problems = []
    content = read_json(Path(folder) / "learned.json", problems)
    if not problems:
        content = content if isinstance(content, dict) else {}

        def numbers(item, *names, least=0):
            found = content
            for part in item.split("."):
                found = found.get(part) if isinstance(found, dict) else None
            return isinstance(found, dict) and all(is_number(found.get(name)) and found[name] > least for name in names)

        cases = content.get("cases")
        checks = {"source": is_text(content.get("source")), "type": content.get("type") in types,
                  **{item: is_number(content.get(item)) and content[item] > 0 for item in ("days", "least_seen")},
                  "runs": numbers("runs", "learn", "compare"), "costs": numbers("costs", "wear_day", "missed", "false_warning"),
                  "speed": numbers("speed", "from", "to"),
                  "cases": isinstance(cases, list) and bool(cases) and all(map(_fits, cases))
                  and {case["wear"] for case in cases} == {True, False},
                  "repair": numbers("repair", "watch_days"), "repair.minutes": numbers("repair.minutes", "other")
                  and all(is_number(value) and value > 0 for value in content["repair"]["minutes"].values()),
                  "repair.cost": numbers("repair.cost", "low", "normal", "peak", "unused_day", "failure")}
        problems = [problem("refused.bad_type_file", file="learned.json", item=item) for item, fits in checks.items()
                    if not fits]
    if problems:
        raise Refused(*problems)
    return content


def _fits(case):
    return isinstance(case, dict) and (is_text(case.get("fault")) if case.get("wear") is True else
                                       case.get("wear") is False and case.get("change") in CHANGES)


def better(comparison):
    """Why a version may not be used. Nothing means that it passed."""
    learned, rule = comparison["learned"], comparison["rule"]
    reasons = [reason for reason, worse in (("missed", learned["missed"] > rule["missed"]),
                                            ("false", learned["false"] > rule["false"])) if worse]
    if learned["days"] is None or rule["days"] is not None and learned["days"] >= rule["days"]:
        reasons.append("later")
    return reasons


class Learned:
    def __init__(self, store, signals, normals, folder, types):
        self.store, self.signals, self.normals = store, signals, normals
        self.settings = read_learned(folder, types)
        self.versions = {}

    def add(self, content, comparison, person, at):
        """Stores a new version. Returns its number."""
        return self.store.add("learned", made=at, person=person, content=dump(content), comparison=dump(comparison))

    def version(self, number):
        if number not in self.versions:
            found = self.store.rows("SELECT * FROM incidents_learned WHERE number = ?", number)
            if not found:
                raise Refused(problem("refused.unknown_version", number=str(number)))
            self.versions[number] = {**dict(found[0]), "content": json.loads(found[0]["content"]),
                                     "comparison": json.loads(found[0]["comparison"])}
        return self.versions[number]

    def in_use(self):
        """The version in use, or None."""
        found = self.store.rows("SELECT version FROM incidents_learned_use ORDER BY number DESC LIMIT 1")
        return found[0]["version"] if found else None

    def list(self):
        uses = [dict(row) for row in self.store.rows("SELECT * FROM incidents_learned_use ORDER BY number")]
        numbers = [row["number"] for row in self.store.rows("SELECT number FROM incidents_learned ORDER BY number")]
        used, found = self.in_use(), []
        for number in numbers:
            item = self.version(number)
            found.append({"number": number, "made": item["made"], "person": item["person"], "in_use": number == used,
                          "refused": better(item["comparison"]), "comparison": item["comparison"],
                          **{name: item["content"][name] for name in ("runs", "seed", "models", "metrics")},
                          "states": len(item["content"]["table"])})
        return {"versions": found, "uses": uses, "source": self.settings["source"]}

    def use(self, number, person, at):
        """Puts a version into use that passed its comparison. None stops the one in use."""
        if number is None and self.in_use() is None:
            raise Refused(problem("refused.no_version_in_use"))
        if number is not None and better(self.version(number)["comparison"]):
            raise Refused(problem("refused.version_not_better", number=str(number)))
        self.store.add("learned_use", at=at, version=number, person=person)

    # --- advice

    def opinion(self, run, resource, now):
        """What the version in use says about a resource, decided every 6 hours. None without a version or for another type.

        state: warns, watches or no_advice with its reason. It warns when it decided so twice in a row.
        """
        number = self.in_use()
        if number is None or resource.split(":")[1] != self.settings["type"]:
            return None
        content, end = self.version(number)["content"], now // LOOK * LOOK
        result = {"version": number, "runs": content["runs"]}
        if self.signals.resources[resource]["fields"].get("model") not in content["models"]:
            return {**result, "state": "no_advice", "reason": "model"}
        known = self.normals.wearing(self.signals.expected(run).get(resource, {}))
        if set(known) != set(content["metrics"]):
            return {**result, "state": "no_advice", "reason": "missing"}
        choices = []
        for moment in (end - LOOK, end):
            changes = self.normals.changes(run, resource, known, moment, now, [BLOCK * HOUR * place for place in range(BLOCKS)], block)
            if isinstance(changes, str):
                return {**result, "state": "no_advice", "reason": changes}
            choice = content["table"].get(seen(changes))
            if choice is None:
                return {**result, "state": "no_advice", "reason": "unknown"}
            choices.append(choice["warn"] > choice["wait"])
        metrics = [name for name, change in zip(known, changes) if min(change[:2]) >= STEPS["worst"][0]]
        return {**result, "state": "warns" if all(choices) else "watches", "reason": None, "metrics": metrics}

