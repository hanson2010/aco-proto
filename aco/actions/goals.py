"""Goals of a runbook: what has to be true after the action, when a normal value alone does not show it."""
import statistics

from ..pkg.files import is_number, is_text

OF = ("target", "standby", "fed")  # the line that is replaced, the other one, and what the other one feeds
JUDGED = ("at_least", "at_most", "fewer_than_before")
BEFORE = 600  # seconds


def are_goals(goals):
    return isinstance(goals, list) and bool(goals) and all(isinstance(goal, dict) and _fits(goal) for goal in goals)


def _fits(goal):
    how = [name for name in JUDGED if name in goal]
    return (set(goal) <= {"of", "types", "metric", *JUDGED} and goal.get("of") in OF and is_text(goal.get("metric"))
            and isinstance(goal.get("types", []), list) and len(how) == 1
            and (goal[how[0]] is True if how[0] == "fewer_than_before" else is_number(goal[how[0]])))


def placed(goals, line, fed):
    """The goals with the resources that they are about."""
    places = {"target": line["parts"], "standby": line["standby_parts"], "fed": fed}
    return [{**goal, "resources": [item for item in places[goal["of"]]
                                   if "types" not in goal or item.split(":")[1] in goal["types"]]} for goal in goals]


def points(goals):
    return sorted({(resource, goal["metric"]) for goal in goals for resource in goal["resources"]})


def _total(readings, resources, metric):
    """The medians of all resources together, or None when one of them has no reading."""
    found = [readings.get((resource, metric)) for resource in resources]
    return sum(map(statistics.median, found)) if found and all(found) else None


def judge(goals, parts, readings, before, expected):
    """readings and before: (resource, metric) -> values; expected: the number of readings that each should have."""
    shown, missing, count = [], 0, 0
    for resource, metric in points(goals):
        found = len(readings.get((resource, metric), ()))
        count += found
        missing += found < expected(resource, metric)
    for goal in goals:
        how, metric = next(name for name in JUDGED if name in goal), goal["metric"]
        if how == "fewer_than_before":
            value, needed = _total(readings, goal["resources"], metric), _total(before, parts, metric)
            met = None not in (value, needed) and value < needed
        else:
            values = [value for resource in goal["resources"] for value in readings.get((resource, metric), ())]
            value, needed = (min if how == "at_least" else max)(values, default=None), goal[how]
            met = value is not None and (value >= needed if how == "at_least" else value <= needed)
        shown.append({"how": how, "metric": metric, "of": goal["of"], "resource": next(iter(goal["resources"]), None),
                      "value": None if value is None else round(value, 2),
                      "needed": None if needed is None else round(needed, 2), "met": met})
    outside = sum(not goal["met"] for goal in shown)
    return {"recovered": not outside and not missing, "readings": count, "outside": outside, "missing": missing,
            "goals": shown}
