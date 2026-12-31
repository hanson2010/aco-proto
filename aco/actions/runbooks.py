"""Runbooks: files that say what can be done about which cause."""
import re
from pathlib import Path

from ..pkg.conditions import are_texts, fill, fits, wrong
from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, is_text, read_json
from .goals import are_goals

LEVELS = ("P0", "P1", "P2", "P3")
OPERATIONS = {"restore_setting": "apply_setting", "restart": None, "use_standby": "use_main"}  # with the operation that undoes it
TARGETS = ("trigger", "cause", "alerting", "whole")  # the last one: the line that the cause is part of
FIELDS = {"name", "tier", "when", "targets", "most_targets", "do", "undo", "steps", "undo_steps", "wait_s", "check_s",
          "interrupts", "repair", "goals", "quiet_time", "loses", "delay", "order", "airport_advice"}


class Runbooks:
    def __init__(self, folder, types):
        self.found, self.types, problems = {}, types, []
        for path in sorted((Path(folder) / "runbooks").glob("*.json")):
            content = read_json(path, problems)
            if content is None:
                continue
            problems += [problem("refused.bad_type_file", file=path.name, item=item)
                         for item in self._wrong(content, types)]
            self.found[path.stem] = content
        if problems:
            raise Refused(*problems)

    def add(self, name, content):
        """One that was accepted here. A file of the catalogue with this name goes first; one that no longer fits the types stays out."""
        if name not in self.found and not self._wrong(content, self.types):
            self.found[name] = content

    def wrong(self, content):
        return self._wrong(content, self.types)

    @staticmethod
    def _wrong(content, types):
        if not isinstance(content, dict):
            return ["runbook"]
        when = content.get("when")
        levels = when.get("criticality", ["P0"]) if isinstance(when, dict) else ["P0"]
        found = wrong({name: item for name, item in when.items() if name != "criticality"} if isinstance(when, dict) else when, types) \
            + sorted(set(content) - FIELDS)
        if not isinstance(levels, list) or not levels or any(item not in LEVELS for item in levels):
            found.append("when.criticality")
        if found:
            return found

        def positive(name):
            return is_number(content.get(name)) and content[name] > 0

        trigger, acts = content["when"].get("trigger"), "do" in content
        checks = {"name": is_text(content.get("name")), "steps": "steps" not in content if "order" in content else are_texts(content.get("steps")),
                  "order": "order" not in content or not acts and Runbooks._is_order(content["order"], types),
                  "airport_advice": "airport_advice" not in content or not acts and is_text(content["airport_advice"]),
                  "targets": content.get("targets") in TARGETS,
                  "tier": content.get("tier") in (("T1", "T2") if acts else ("T3",)),
                  "when.trigger": content.get("targets") != "trigger" or trigger in ("setting", "change")}
        whole, loses, delay = content.get("targets") == "whole", content.get("loses", []), content.get("delay")
        checks |= {"quiet_time": "quiet_time" not in content or positive("quiet_time") and content["quiet_time"] <= 1440,
                   "goals": whole == ("goals" in content) and (not whole or are_goals(content["goals"])),
                   "loses": isinstance(loses, list) and all(isinstance(item, str) and item in types for item in loses),
                   "delay": delay is None or isinstance(delay, dict) and is_text(delay.get("per_minute"))
                   and is_number(delay.get("seconds"))}
        if acts:
            known = isinstance(content["do"], str) and content["do"] in OPERATIONS
            undo = OPERATIONS[content["do"]] if known else None
            checks |= {"do": known and (not whole or content["do"] == "use_standby"), "undo": "undo" in content and content["undo"] == undo,
                       "undo_steps": undo is None or are_texts(content.get("undo_steps")),
                       "wait_s": positive("wait_s"), "interrupts": isinstance(content.get("interrupts"), bool), "check_s": positive("check_s"),
                       "most_targets": isinstance(content.get("most_targets"), int) and positive("most_targets")}
            checks["repair"] = "repair" not in content or are_texts(content["repair"])
            if content["do"] == "restore_setting" and trigger != "setting":
                checks["when.trigger"] = False
        return [name for name, right in checks.items() if not right]

    @staticmethod
    def _is_order(order, types):
        return isinstance(order, list) and bool(order) and all(
            isinstance(item, dict) and item.get("type") in types and is_text(item.get("step")) for item in order)

    def suits(self, name, kind_of_resource, kind_of_cause, change, criticality=None):
        """criticality: of the resource that is the cause. A runbook that is limited to some never fits without it."""
        when = self.found[name]["when"] if name in self.found else None
        return when is not None and fits(when, kind_of_resource, kind_of_cause, change) \
            and criticality in when.get("criticality", [criticality])

    def choose(self, kind_of_resource, kind_of_cause, change, criticality=None):
        """The name of the runbook that fits with the most conditions, or None."""
        fitting = [name for name in self.found if self.suits(name, kind_of_resource, kind_of_cause, change, criticality)]
        return min(fitting, key=lambda name: (-len(self.found[name]["when"]), name), default=None)


def described(runbook, t):
    """What a runbook does, as texts for people before there is any incident: what it is filled with stands in brackets."""
    def texts(name):
        return [re.sub(r"\{(\w+)\}", lambda found: f"[{t(f'runbook.slot_{found[1]}')}]", t.content(item)) for item in runbook.get(name, ())]
    return {"steps": texts("steps") or [re.sub(r"\{\w+\}", f"[{t('runbook.slot_resources')}]", t.content(item["step"])) for item in runbook.get("order", ())],
            "undo_steps": texts("undo_steps"), "repair": texts("repair")}


def joined(names, text):
    """Several names as one text for each language of the text."""
    languages = text if isinstance(text, dict) else ["en"]
    return {language: ", ".join(fill({language: "{name}"}, {"name": name})[language] for name in names)
            for language in languages}


def filled(runbook, values, abnormal):
    """abnormal: type -> names of the abnormal resources. Of an order, only the steps for these types are given."""
    steps = [fill(step, values) for step in runbook.get("steps", ())]
    steps += [fill(item["step"], {"resources": joined(abnormal[item["type"]], item["step"])})
              for item in runbook.get("order", ()) if item["type"] in abnormal]
    return {"name": runbook["name"], "steps": steps,
            **({"airport_advice": fill(runbook["airport_advice"], values)} if "airport_advice" in runbook else {}),
            "undo_steps": [fill(step, values) for step in runbook.get("undo_steps", [])],
            "repair": [fill(step, values) for step in runbook.get("repair", [])]}
