"""Reads and checks scenarios, faults and the usual values of simulated metrics."""
import math
from pathlib import Path

from ..pkg import times
from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, is_text, read_json
from .flights import read_pattern
from .operations import OPERATIONS, WRONG

EFFECTS = ("factor", "add", "to", "rise")
KINDS = ("degraded", "overloaded", "failed", "silent", "not_measured", "declining", "alarm", "reported")
STEP = 5  # seconds, if a scenario states no other
LOADS = ("low", "normal", "peak")
LEVELS = ("info", "warning", "error")
DAY_MINUTES = 1440
TROUBLES = ("silent", "cut", "denied", "restarted")  # what can be wrong with the interface of a controller
QUALITIES = ("good", "uncertain", "bad")  # what a controller can say about the value of a broken sensor
SOURCES = {"readings": "metric", "logs": "log", "traces": "trace", "changes": "change"}


class Files:
    def __init__(self, folder, graph, signals, measured=()):
        """measured: the services whose availability is measured."""
        self.folder, self.graph, self.signals, self.measured = Path(folder), graph, signals, measured
        self.problems = []
        self.usual = read_json(self.folder / "usual.json", self.problems)
        self._stop_on_problems()
        if not isinstance(self.usual, dict):
            raise Refused(problem("refused.bad_type_file", file="usual.json", item="usual"))
        wrong = [kind for kind, content in self.usual.items() for metric in content.get("metrics", {}).values()
                 if not isinstance(metric.get("needs_updates", False), bool)]
        if wrong:
            raise Refused(problem("refused.bad_type_file", file="usual.json", item=f"{wrong[0]}.needs_updates"))
        for kind, content in self.usual.items():
            for name, metric in content.get("metrics", {}).items():
                if not self._follows(metric.get("follows"), content["metrics"]):
                    self._bad("usual.json", f"{kind}.{name}.follows")
                if not isinstance(metric.get("follows_baggage", False), bool):
                    self._bad("usual.json", f"{kind}.{name}.follows_baggage")
                for item in ("from_plant", "history"):
                    if not isinstance(metric.get(item, False), bool):
                        self._bad("usual.json", f"{kind}.{name}.{item}")
                for item in ("day_to_day", "standby"):
                    if not is_number(metric.get(item, 0)):
                        self._bad("usual.json", f"{kind}.{name}.{item}")
        self._stop_on_problems()
        self.flights = read_pattern(self.folder)

    @staticmethod
    def _follows(follows, metrics):
        """A metric can follow another one that itself follows none."""
        return follows is None or (isinstance(follows, dict) and is_number(follows.get("per_unit"))
                                   and "follows" not in metrics.get(follows.get("metric"), {"follows": None}))

    def _stop_on_problems(self):
        if self.problems:
            found, self.problems = self.problems, []
            raise Refused(*found)

    def scenarios(self):
        """Name -> titles of every scenario."""
        found = {}
        for path in sorted((self.folder / "scenarios").glob("*.json")):
            content = read_json(path, self.problems)
            found[path.stem] = content.get("name", path.stem) if isinstance(content, dict) else path.stem
        self._stop_on_problems()
        return found

    def stories(self):
        """Name -> the explanation for people, of every scenario that has one: about, events, answer and the start of the scenario."""
        found = {}
        for path in sorted((self.folder / "scenarios").glob("*.json")):
            content = read_json(path, [])
            if isinstance(content, dict) and "story" in content and self._fits_story(content["story"]) and isinstance(content.get("start"), str):
                found[path.stem] = {**content["story"], "start": content.get("start")}
        return found

    @staticmethod
    def _fits_story(story):
        return isinstance(story, dict) and is_text(story.get("about")) and is_text(story.get("answer")) \
            and isinstance(story.get("events"), list) and all(
                isinstance(item, dict) and is_number(item.get("at_minute")) and is_text(item.get("text")) for item in story["events"])

    def groups(self):
        """Every scenario in the order of scenario-groups.json: (names of the group, [(name, titles, minutes)]).

        Those that the file does not name come last, without a group."""
        path, left = self.folder / "scenario-groups.json", self.scenarios()
        content = read_json(path, self.problems) if path.exists() else []
        if not self.problems and not (isinstance(content, list) and all(
                isinstance(item, dict) and is_text(item.get("name")) and isinstance(item.get("scenarios"), list)
                and all(isinstance(name, str) for name in item["scenarios"]) for item in content)):
            self._bad(path.name, "groups")
        self._stop_on_problems()
        found = []
        for item in [*content, {"name": None, "scenarios": list(left)}]:
            names = [name for name in dict.fromkeys(item["scenarios"]) if name in left]
            if names:
                found.append((item["name"], [(name, left.pop(name), self._minutes(name)) for name in names]))
        return found

    def _minutes(self, name):
        """How long it takes in simulated time, or None if its file does not say it correctly."""
        content = read_json(self.folder / "scenarios" / f"{name}.json", [])
        minutes = content.get("minutes") if isinstance(content, dict) else None
        return minutes if is_number(minutes) else None

    def scenario(self, name):
        path = self.folder / "scenarios" / f"{name}.json"
        if Path(name).name != name or not path.exists():
            raise Refused(problem("refused.unknown_scenario", name=name))
        content = read_json(path, self.problems)
        self._stop_on_problems()
        self._check_scenario(path.name, content)
        self._stop_on_problems()
        content.pop("story", None)  # only for people: another wording does not make it another scenario
        content = {"changes": [], "unreadable": [], "traces": [], "silent": [], "alerts": [], "operations": [],
                   "flight_load": None, "flights": None, "used_before": {}, "flight_updates": "usual",
                   "more_flights": [], "weather": {"mean": 28, "swing": 4}, "water_setting": 7, "doors": [], "step_s": STEP, "through_points": False, "connection_lost": [],
                   "interfaces": [], "sensors": [],
                   **content}
        # The flight plan begins a day before the run and ends two days after its last one.
        for place, first, rest in (("flight_load", 0, 0), ("flights", -1, 2)):
            if isinstance(content[place], dict):  # the same on every day
                content[place] = [{**item, "from_minute": day + item["from_minute"]}
                                  for day in range(first * DAY_MINUTES, math.ceil(content["minutes"]) + rest * DAY_MINUTES,
                                                   DAY_MINUTES) for item in content[place]["each_day"]]
        content["faults"] = [{"strength": 1, "spread": True, "minutes": None, **fault,
                              "effects": self._fault(fault["fault"])} for fault in content["faults"]]
        self._stop_on_problems()
        for fault in content["faults"]:
            if "use_standby" in fault["effects"].get("ended_by", []) and not self.graph.standbys(fault["target"]):
                raise Refused(problem("refused.no_standby", name=name, id=fault["target"]))
        return content

    def _bad(self, file, item):
        self.problems.append(problem("refused.bad_type_file", file=file, item=item))

    def _check_scenario(self, file, content):
        if not isinstance(content, dict):
            self._bad(file, "scenario")
            return
        start = times.parse(content.get("start"))
        for item, right in {
                "name": is_text(content.get("name")), "start": start is not None and start.tzinfo is not None,
                "minutes": is_number(content.get("minutes")) and content["minutes"] > 0,
                "senders": isinstance(content.get("senders"), list) and bool(content["senders"]),
                "faults": isinstance(content.get("faults"), list),
                "step_s": self._fits_step(content.get("step_s", STEP)),
                "through_points": isinstance(content.get("through_points", False), bool),
                "connection_lost": self._fits_spans(content.get("connection_lost", [])),
                "interfaces": self._fits_interfaces(content.get("interfaces", [])),
                "sensors": self._fits_sensors(content.get("sensors", [])),
                "story": "story" not in content or self._fits_story(content["story"]),
                "expected": self._expected_fits(content.get("expected"))}.items():
            if not right:
                self._bad(file, item)
        if self.problems:
            return
        known = self.signals.known
        for place in ("changes", "silent", "alerts", "unreadable", "traces", "operations"):
            if not isinstance(content.get(place, []), list):
                self._bad(file, place)
                return
        used = [*content["senders"], *(item for trace in content.get("traces", []) for item in trace)]
        for place, field in (("faults", "target"), ("changes", "resource"), ("silent", "resource"),
                             ("alerts", "resource"), ("interfaces", "controller")):
            for item in content.get(place, []):
                if not isinstance(item, dict) or not is_number(item.get("at_minute")):
                    self._bad(file, f"{place}.at_minute")
                else:
                    used.append(item.get(field))
        for item in content.get("unreadable", []):
            if not isinstance(item, dict) or item.get("source") not in SOURCES or not is_number(item.get("at_minute")):
                self._bad(file, "unreadable")
        for item in content.get("changes", []):
            named = [is_text(item.get(name)) for name in ("setting", "before", "after")] if isinstance(item, dict) else []
            if any(named) and not all(named):
                self._bad(file, "changes.setting")
        for item in content.get("operations", []):
            if not isinstance(item, dict) or item.get("do") not in OPERATIONS or item.get("result") not in WRONG:
                self._bad(file, "operations")
        self._check_loads(file, "flight_load", content.get("flight_load", []))
        if "flights" in content and not self._check_loads(file, "flights", content["flights"]):
            self._bad(file, "flights")
        if not self._fits_more(content.get("more_flights", [])) or content.get("more_flights") and not content.get("flights"):
            self._bad(file, "more_flights")
        for item, fits in self._cooling_fits(content).items():
            if not fits:
                self._bad(file, item)
        if content.get("flight_updates", "usual") not in ("usual", "none"):
            self._bad(file, "flight_updates")
        before = content.get("used_before", {})
        if not (isinstance(before, dict) and all(is_number(value) and value >= 0 for value in before.values())):
            self._bad(file, "used_before")
        else:
            used += before
            unmeasured = set(before) - set(self.measured)
            if unmeasured:
                self._bad(file, "used_before")
        for fault in content["faults"]:
            if isinstance(fault, dict) and not (
                    isinstance(fault.get("fault"), str) and is_number(fault.get("strength", 1))
                    and isinstance(fault.get("spread", True), bool) and is_number(fault.get("minutes") or 1)):
                self._bad(file, "faults")
        for identifier in used:
            if identifier not in known:
                self.problems.append(problem("refused.unknown_target", file=file, id=str(identifier)))
        for identifier in content["senders"]:
            kind = str(identifier).split(":")[1:2]
            if identifier in known and {
                    name for name, metric in known[identifier].items() if not metric.calculated} - set(self.usual.get(kind[0], {}).get("metrics", {})):
                self._bad("usual.json", kind[0])
        for identifier in content["senders"]:
            for name, metric in known.get(identifier, {}).items():
                if metric.interval % content.get("step_s", STEP):
                    self._bad(file, f"step_s ({identifier.split(':')[1]}.{name})")
                    return

    def _check_loads(self, file, place, loads):
        """Periods that begin after each other. Returns whether there is at least one."""
        if isinstance(loads, dict) and set(loads) == {"each_day"}:
            loads = loads["each_day"]
            if not (isinstance(loads, list) and loads and all(
                    isinstance(item, dict) and is_number(item.get("from_minute")) and 0 <= item["from_minute"] < DAY_MINUTES
                    for item in loads)):
                self._bad(file, place)
        if not (isinstance(loads, list) and all(
                isinstance(item, dict) and is_number(item.get("from_minute")) and item.get("load") in LOADS
                for item in loads)) or [item["from_minute"] for item in loads] != sorted(
                    {item["from_minute"] for item in loads}):
            self._bad(file, place)
            return False
        return bool(loads)

    def _cooling_fits(self, content):
        """Weather, the setting at the beginning, and doors that let warm air in."""
        weather, doors = content.get("weather", {"mean": 0, "swing": 0}), content.get("doors", [])
        return {"weather": isinstance(weather, dict) and is_number(weather.get("mean")) and is_number(weather.get("swing"))
                and isinstance(weather.get("days", [0]), list) and bool(weather.get("days", [0]))
                and all(map(is_number, weather.get("days", [0]))),
                "water_setting": is_number(content.get("water_setting", 7)),
                "doors": isinstance(doors, list) and all(
                    isinstance(item, dict) and item.get("area") in self.signals.cooling.places
                    and all(is_number(item.get(name)) and item[name] >= 0 for name in ("at_minute", "minutes", "more_kw", "warmer_k"))
                    for item in doors)}

    def _fits_more(self, groups):
        """Groups of flights in addition to the usual ones."""
        gates = {item["location"] for item in self.signals.resources.values() if item["type"] == "gate"}

        def fits(item):
            delay = item.get("delay", {"at_minute": 0, "minutes": 1})
            return (item.get("flight") in ("arrival", "departure") and item.get("area") in gates
                    and all(isinstance(item.get(name), int) and item[name] > 0 for name in ("count", "passengers"))
                    and is_number(item.get("from_minute")) and is_number(item.get("until_minute"))
                    and item["from_minute"] < item["until_minute"] and isinstance(delay, dict)
                    and is_number(delay.get("at_minute")) and is_number(delay.get("minutes")) and delay["minutes"] > 0)
        return isinstance(groups, list) and all(isinstance(item, dict) and fits(item) for item in groups)

    @staticmethod
    def _fits_step(step):
        return isinstance(step, int) and step > 0 and step % STEP == 0 and 3600 % step == 0

    @staticmethod
    def _fits_spans(spans):
        return isinstance(spans, list) and all(
            isinstance(item, dict) and is_number(item.get("at_minute")) and is_number(item.get("minutes"))
            and item["minutes"] > 0 for item in spans)

    @staticmethod
    def _fits_interfaces(items):
        return isinstance(items, list) and all(
            isinstance(item, dict) and isinstance(item.get("controller"), str) and item.get("how") in TROUBLES
            and isinstance(item.get("protocol", ""), str) and is_number(item.get("at_minute"))
            and is_number(item.get("minutes", 1)) and item.get("minutes", 1) > 0 for item in items)

    def _fits_sensors(self, items):
        def fits(item):
            metric = self.signals.known.get(str(item.get("resource")), {}).get(str(item.get("metric")))
            return metric is not None and not metric.calculated and item.get("quality") in QUALITIES and is_number(item.get("value"))
        return isinstance(items, list) and all(
            isinstance(item, dict) and fits(item) and is_number(item.get("at_minute"))
            and is_number(item.get("minutes", 1)) and item.get("minutes", 1) > 0 for item in items)

    @staticmethod
    def _expected_fits(expected):
        return (isinstance(expected, dict) and isinstance(expected.get("incidents"), int)
                and isinstance(expected.get("not_allowed", []), list)
                and all(isinstance(item, dict) and "resource" in item and ("kind" in item or "state" in item)
                        for item in expected.get("not_allowed", []))
                and (expected["incidents"] == 0 or expected.get("kind") in KINDS
                     or expected.get("kind") == expected.get("cause") == "unknown"))

    def fault(self, name):
        found = self._fault(name)
        self._stop_on_problems()
        return found

    def _fault(self, name):
        path = self.folder / "faults" / f"{name}.json"
        content = read_json(path, self.problems) if Path(name).name == name and path.exists() else None
        if not isinstance(content, dict) or not isinstance(content.get("target"), dict):
            self._bad(f"{name}.json", "target")
            return None
        ended_by = content.get("ended_by", [])
        if not isinstance(ended_by, list) or not all(item in OPERATIONS for item in ended_by):
            self._bad(path.name, "ended_by")
        if not is_number(content["target"].get("delay_s", 0)):
            self._bad(path.name, "target.delay_s")
        for part in (content["target"], *content.get("spread", [])):
            for metric, effect in part.get("metrics", {}).items():
                if not isinstance(effect, dict) or len(effect) != 1 or not set(effect) <= set(EFFECTS):
                    self._bad(path.name, metric)
                elif "rise" in effect and not (isinstance(effect["rise"], dict) and set(effect["rise"]) == {
                        "per_s", "clears_s"} and all(map(is_number, effect["rise"].values())) and effect["rise"]["per_s"]
                        and effect["rise"]["clears_s"] > 0):
                    self._bad(path.name, metric)
            if not isinstance(part.get("silent", False), bool):
                self._bad(path.name, "silent")
            for log in part.get("logs", []):
                if log.get("level") not in LEVELS or not is_text(log.get("text")) or not is_number(log.get("every_s")):
                    self._bad(path.name, "logs")
        for part in content.get("spread", []):
            if not isinstance(part.get("steps"), int) or part["steps"] == 0 or not is_number(part.get("delay_s")):
                self._bad(path.name, "spread")
        return content
