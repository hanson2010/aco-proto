"""Descriptions of failures from files, and how well they fit the signs of a resource."""
from pathlib import Path

from ..pkg.conditions import are_texts
from ..pkg.errors import Refused, problem
from ..pkg.files import is_text, read_json

SHOWS = ("slowly", "suddenly", "outside")  # the last one for metrics without wear
TEXTS = ("name", "part", "function", "failure", "mechanism", "source")
FIELDS = {*TEXTS, "types", "signs", "unlike", "checks", "steps"}
LEAST_FIT = 0.6
REQUIRED, FURTHER, UNLIKE = 2, 1, 2  # points
OTHER = ("other", "none")  # findings that name no description
MOST_INTERVAL = 300  # a jump needs three readings within a quarter of an hour


def read_failures(folder, metrics):
    """Name -> content of all files of a folder, or a refusal. metrics: resource type -> metric -> definition."""
    problems, found, paths = [], {}, sorted(Path(folder).glob("*.json"))
    if not paths:
        raise Refused(problem("refused.no_files", folder=str(folder)))
    names = {path.stem for path in paths}
    for path in paths:
        content = read_json(path, problems)
        if content is not None:
            problems += [problem("refused.bad_type_file", file=path.name, item=item)
                         for item in _wrong(path.stem, content, metrics, names)]
            found[path.stem] = content
    if problems:
        raise Refused(*problems)
    return {name: {"unlike": [], "checks": {}, **content} for name, content in found.items()}


def _wrong(name, content, metrics, names):
    if not isinstance(content, dict):
        return ["failure"]
    if name in OTHER:
        return [name]
    types, signs, unlike = content.get("types"), content.get("signs"), content.get("unlike", [])
    checks = content.get("checks", {})
    wrong = sorted(set(content) - FIELDS) + [item for item in TEXTS if not is_text(content.get(item))]
    wrong += [item for item, right in {
        "types": isinstance(types, list) and types and all(isinstance(kind, str) and kind in metrics for kind in types),
        "steps": are_texts(content.get("steps")), "signs": isinstance(signs, list) and signs,
        "unlike": isinstance(unlike, list),
        "checks": isinstance(checks, dict) and all(map(is_text, checks.values()))}.items() if not right]
    if {"types", "signs", "unlike", "checks"} & set(wrong):
        return wrong
    known = [metrics[kind] for kind in types]
    wrong += [f"signs.{number}" for number, sign in enumerate(signs, 1) if not _is_sign(sign, known)]
    wrong += [f"unlike.{number}" for number, item in enumerate(unlike, 1)
              if not isinstance(item, dict) or set(item) != {"failure", "metric"} or item["failure"] == name
              or str(item["failure"]) not in names or not all(str(item["metric"]) in one for one in known)]
    if wrong:
        return wrong
    used = [sign["metric"] for sign in signs]
    required = [sign["metric"] for sign in signs if sign.get("required")]
    if len(required) != 1 or len(set(used)) < len(used):
        return ["signs"]
    return [f"checks.{metric}" for metric in [*required, *(item["metric"] for item in unlike)] if metric not in checks]


def _is_sign(sign, known):
    if not isinstance(sign, dict) or not set(sign) <= {"metric", "shows", "required"} or sign.get("shows") not in SHOWS \
            or not isinstance(sign.get("required", False), bool):
        return False
    found = [one.get(str(sign.get("metric"))) for one in known]
    return all(metric is not None and ("wear" in metric) == (sign["shows"] != "outside")
               and (sign["shows"] != "suddenly" or metric["interval_s"] <= MOST_INTERVAL) for metric in found)


def needed(content):
    """The metrics that a description looks at."""
    return {sign["metric"] for sign in content["signs"]} | {item["metric"] for item in content["unlike"]}


def compare(descriptions, states, experience):
    """(failures that fit, the best first; failures that are ruled out although one of their signs is there).

    descriptions: name -> (version, content). states: metric -> state with its values.
    experience(name, signs): how often findings with the same signs were right and wrong.
    """
    fitting, ruled_out = [], []
    for name, (version, content) in descriptions.items():
        present, against, missing, points, lost, possible = [], [], [], 0, 0, True
        for sign in content["signs"]:
            worth, state = REQUIRED if sign.get("required") else FURTHER, states[sign["metric"]]
            entry = {"metric": sign["metric"], "shows": sign["shows"], **state}
            if state["state"] == "missing":
                if sign.get("required"):
                    missing.append(sign["metric"])
            elif state["state"] == sign["shows"]:
                present.append(entry)
                points += worth
            else:
                against.append(entry)
                lost += worth
                possible &= not sign.get("required")
        for item in content["unlike"]:
            state = states[item["metric"]]
            if state["state"] == "missing":
                missing.append(item["metric"])
            elif state["state"] != "normal":
                against.append({"metric": item["metric"], "shows": "normal", "unlike": item["failure"], **state})
                lost += UNLIKE
        if not present:
            continue
        fit = points / (points + lost)
        right, wrong = experience(name, [entry["metric"] for entry in present])
        entry = {"failure": name, "version": version, "fit": round(fit, 2), "for": present, "against": against,
                 "missing": missing, "right": right, "wrong": wrong}
        if possible and fit >= LEAST_FIT:
            fitting.append((-fit * (right + 1) / (right + wrong + 2), name, entry))
        else:
            ruled_out.append(entry)
    return [entry for *_, entry in sorted(fitting, key=lambda item: item[:2])], ruled_out
