"""Rules that say which preventive records fit a cause. The first rule that fits is used."""
from pathlib import Path

from ..pkg.conditions import fill, fits, wrong
from ..pkg.errors import Refused, problem
from ..pkg.files import is_text, read_json

KINDS = ("inspection", "change_rule", "failure_mode", "failure_change", "drill", "capacity")  # failure_mode: a reference case


def read_rules(folder, types):
    path, problems = Path(folder) / "prevention.json", []
    content = read_json(path, problems)
    if not problems:
        problems = [problem("refused.bad_type_file", file=path.name, item=item) for item in _wrong(content, types)]
    if problems:
        raise Refused(*problems)
    return content


def _wrong(content, types):
    if not isinstance(content, list):
        return ["rules"]
    found = []
    for rule in content:
        if not isinstance(rule, dict) or not isinstance(rule.get("propose"), list):
            found.append("propose")
            continue
        found += wrong(rule.get("when"), types)
        for item in rule["propose"]:
            if not isinstance(item, dict) or item.get("kind") not in KINDS or not is_text(item.get("text")) \
                    or item.get("found", "other") != "other":
                found.append("propose")
    return found


def fitting(rules, kind_of_resource, kind_of_cause, change, values, found=None):
    """(kind, text) of every record to propose. found: what people found on site, if they did.

    A failure that is already described, or no failure at all, needs no new failure mode.
    """
    for rule in rules:
        if fits(rule["when"], kind_of_resource, kind_of_cause, change):
            items = rule["propose"]
            if found:
                own = [item for item in items if item.get("found") == found]
                replaced = {item["kind"] for item in own} | ({"failure_mode"} if found != "other" else set())
                items = [item for item in items if item in own or item["kind"] not in replaced]
            else:
                items = [item for item in items if "found" not in item]
            return [(item["kind"], fill(item["text"], values)) for item in items]
    return []
