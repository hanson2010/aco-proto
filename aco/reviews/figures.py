"""Figures over several runs, their goals, and the comparison of two runs. Every figure names what it comes from."""
import statistics
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import read_numbers
from .building import seconds

SETTINGS = ("detect_minutes", "cause_share", "approval_minutes", "agreement_warn_share", "agreement_least")
FIGURES = ("detect", "recover", "alerts", "cause", "agreement", "actions", "undone", "repeats", "wear")
APPROVALS = ("approved_once", "approved")


def read_settings(catalogue):
    problems = []
    found = read_numbers(Path(catalogue) / "figures.json", SETTINGS, problems)
    if problems:
        raise Refused(*problems)
    return found


def parse(text):
    """The first and the last run of a period such as 1-5 or 3."""
    first, _, last = text.partition("-")
    if not (first.isdecimal() and (last or first).isdecimal() and 1 <= int(first) <= int(last or first)) or text.endswith("-"):
        raise Refused(problem("refused.bad_runs", value=text))
    return int(first), int(last or first)


def waited(actions, least, until):
    """Seconds by which the approvals took less time in the run than people need."""
    missing = 0
    for action in actions:
        before = seconds(action["at"])
        for step in action["records"]:
            at = seconds(step["at"])
            if step["kind"] in APPROVALS and (until is None or at <= until):
                missing += max(0, least - (at - before))
                before = at
    return missing


def confirming(shown, asked, least, until):
    """The same for confirming the cause. asked: when the run stopped for it, or None."""
    if asked is None or not shown["confirmed"]:
        return 0
    at = seconds(shown["confirmed"]["at"])
    return max(0, least - (at - asked)) if until is None or at <= until else 0


def fact(shown, response, actions, right, end, approval_s, asked=None):
    """What the figures need from one incident. end: the last moment of its run; asked: when it stopped for the cause."""
    began, back = seconds(response["start"]), [alert["back"] or alert["ended"] for alert in shown["alerts"]]
    normal = max(map(seconds, back)) if all(back) else None
    extra = waited(actions, approval_s, normal) + confirming(shown, asked, approval_s, normal)
    carried = [{"action": action["number"], "verified": "verified" in kinds, "undone": "undone" in kinds} for action in actions
               for kinds in [{step["kind"] for step in action["records"]}] if "carried_out" in kinds]
    return {"incident": shown["number"], "run": shown["run"], "cause": shown["cause"], "confidence": shown["confidence"],
            "result": shown["result"], "wear": any(alert["kind"] == "declining" for alert in shown["alerts"]),
            "known": response["known"], "detect_s": response["detected_s"] if response["known"] else None,
            "recover_s": None if normal is None or not response["known"] else normal - began + extra,
            "lasted_s": (end if normal is None else normal) - began + extra,  # at least, when it is not over
            "approvals_s": extra, "alerts": len(shown["alerts"]), "right": right, "actions": carried,
            # how a person confirmed the cause: first, other or outside the ranking; None when not confirmed or not recorded
            "agreement": (shown["confirmed"] or {}).get("agreement")}


def right(shown, cause):
    """Whether the cause is among the first three. A cause that cannot be known has to be shown as unknown."""
    if cause == "unknown":
        return shown["result"] == "unknown"
    return cause in [item["resource"] for item in shown["candidates"][:3]]


def _figure(entries, left_out=0, scale=1, total=False):
    values = [item["value"] for item in entries]
    return {"value": None if not entries else sum(values) if total else round(statistics.fmean(values) / scale, 3),
            "from": len(entries), "left_out": left_out, "entries": entries}


def agreement(facts, settings):
    """The share of confirmed causes that were ranked first. Not available below the least number of confirmations;
    warn: so high that people may be confirming without checking."""
    found = [{"incident": item["incident"], "run": item["run"], "agreement": item["agreement"],
              "value": int(item["agreement"] == "first")} for item in facts if item["agreement"]]
    figure = _figure(found, len(facts) - len(found))
    if len(found) < settings["agreement_least"]:
        figure["value"] = None
    figure["warn"] = figure["value"] is not None and figure["value"] > settings["agreement_warn_share"]
    return figure


def calculate(facts, repeats, confirmed, settings):
    """facts: of the incidents of a period. repeats: those of them that came back; confirmed: how many have a confirmed cause."""
    def entries(items, name):
        return [{"incident": item["incident"], "run": item["run"], "value": item[name]} for item in items if item[name] is not None]

    def figure(items, name, **options):
        found = entries(items, name)
        return _figure(found, len(items) - len(found), **options)

    sudden, worn = [item for item in facts if not item["wear"]], [item for item in facts if item["wear"]]
    actions = [{"incident": item["incident"], "run": item["run"], **action} for item in facts for action in item["actions"]]

    def share(name):
        return _figure([{**{key: item[key] for key in ("incident", "run", "action")}, "value": int(item[name])} for item in actions])

    again = _figure([{**item, "value": 1} for item in repeats], len(facts) - confirmed, total=True)
    again |= {"value": len(repeats) if confirmed else None, "from": confirmed}
    return {"detect": figure(sudden, "detect_s"), "recover": figure(sudden, "recover_s"), "alerts": figure(facts, "alerts"),
            "cause": figure(facts, "right"), "agreement": agreement(facts, settings), "actions": share("verified"), "undone": share("undone"), "repeats": again,
            "wear": figure(worn, "detect_s", scale=86400)}


def goals(figures, facts, without, settings):
    """without(fact): the same fault without actions, or None when nobody has run it."""
    def state(value, met):
        return "not_available" if value is None else "met" if met(value) else "missed"

    acted = [(item, without(item)) for item in facts if item["actions"] and item["known"] and not item["wear"]]
    pairs = [(item["lasted_s"], other["lasted_s"]) for item, other in acted if other]
    ours, theirs = (round(statistics.fmean(part)) for part in zip(*pairs)) if pairs else (None, None)
    return {"detect": {"state": state(figures["detect"]["value"], lambda value: value <= settings["detect_minutes"] * 60),
                       "minutes": settings["detect_minutes"]},
            "cause": {"state": state(figures["cause"]["value"], lambda value: value >= settings["cause_share"]),
                      "share": settings["cause_share"]},
            "recover": {"state": state(ours, lambda value: value < theirs), "with_s": ours, "without_s": theirs, "from": len(pairs),
                        "missing": sorted({item["run"] for item, other in acted if not other})}}


def flat(settings):
    """The settings of a run, each with its own name."""
    return {**{name: value for name, value in settings.items() if name != "analysis"}, **settings["analysis"]}


def differences(one, other):
    """Everything in the settings of two runs that differs, or the reason why they cannot be compared."""
    numbers = {"one": str(one["run"]), "other": str(other["run"])}
    for item in (one, other):
        if item["state"] != "finished":
            raise Refused(problem("refused.run_unfinished", run=str(item["run"])))
    for name in ("scenario", "seed", "content"):
        if one[name] != other[name]:
            raise Refused(problem(f"refused.other_{name}", **numbers))
    for item in (one, other):
        if item["settings"] is None:
            raise Refused(problem("refused.run_without_settings", run=str(item["run"])))
    first, second = flat(one["settings"]), flat(other["settings"])
    found = [{"setting": name, "values": [first.get(name), second.get(name)]} for name in sorted({*first, *second})
             if first.get(name) != second.get(name)]
    if not found:
        raise Refused(problem("refused.same_settings", **numbers))
    return found
