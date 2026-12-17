"""Produces the data of a simulated airport. The same scenario and seed always give the same data."""
import copy
import math
import random
import threading
from dataclasses import dataclass, replace

from ..pkg import times
from .cooling import CoolingPlant
from .files import SOURCES
from .flights import Plan
from .lines import Lines
from .operations import OPERATIONS
from .people import People

DAY, HISTORY_STEP = 86400, 300
LOG_EVERY, TRACE_EVERY = 60, 10
COUNTED_BEFORE = 3600  # seconds before a run at which its counters were at 0


@dataclass
class Effect:
    resource: str
    since: float
    until: float
    strength: float
    content: dict
    delay: float = 0
    target: str = ""  # of the fault
    ended_by: tuple = ()
    switches: tuple = ()  # (time, on) for every operation that ended it or brought it back

    def active(self, at):
        switched = [on for since, on in self.switches if since <= at]
        return self.since <= at < self.until and (not switched or switched[-1])

    def risen(self, at, rise):
        """How far a value has risen by now, or fallen with a negative per_s: steadily while the fault is active, and back within clears_s after it."""
        if at <= self.since:
            return 0
        level, falls, was_on = 0, 0, False
        turns = sorted({time for time in (self.until, *(time for time, _ in self.switches)) if self.since < time < at})
        for since, until in zip([self.since, *turns], [*turns, at]):
            on = self.active(since)
            if was_on and not on:
                falls = level / rise["clears_s"]
            was_on = on
            rest = level - falls * (until - since)
            level = level + rise["per_s"] * (until - since) if on else rest if rest * level > 0 else 0
        return level


class Plant:
    def __init__(self, files, scenario, seed, paths):
        self.graph = files.graph
        self.signals, self.usual, self.scenario, self.seed = files.signals, files.usual, scenario, seed
        self.start = int(times.parse(scenario["start"]).timestamp())
        self.end = self.start + round(scenario["minutes"] * 60)
        self.senders, self.step = scenario["senders"], scenario["step_s"]
        self.collected = set()  # read through measuring points instead of sending by themselves
        self.counted = None, 0
        self.totals, self.counting = {}, threading.Lock()
        self.lines = Lines(self.graph, self.signals.resources)
        self.plan = self._plan(files.flights)
        self.people = self.plan and People(self.plan, self.signals.passengers.stays, self.signals.resources, self.chance)
        self.cooling = CoolingPlant(self, self.signals.cooling)
        self.effects = [effect for fault in scenario["faults"] for effect in self._effects(fault, paths)]

    def _plan(self, pattern):
        """The flight plan of a run. It is always the same for the same run. None if the scenario states the load."""
        if not self.scenario.get("flights") or self.scenario["flight_load"] is not None:
            return None
        return Plan(pattern, [(item["from_minute"], item["load"]) for item in self.scenario["flights"]], self.start, self.end,
                    self.signals.resources, self.chance, self.scenario.get("more_flights", ()),
                    round(self.graph.zone.utcoffset(None).total_seconds()))

    def _effects(self, fault, paths):
        since = self.start + fault["at_minute"] * 60
        until = since + fault["minutes"] * 60 if fault["minutes"] else math.inf
        target, content = fault["target"], fault["effects"]
        ended_by = tuple(content.get("ended_by", ()))
        yield Effect(target, since, until, fault["strength"], content["target"], 0, target, ended_by)
        if not fault["spread"]:
            return
        for part in content.get("spread", []):
            reached = paths.affected(target) if part["steps"] > 0 else paths.causes(target)
            for other in self.senders:
                if len(reached.get(other, ())) == abs(part["steps"]) and other.split(":")[1] in part["types"]:
                    yield Effect(other, since + part["delay_s"], until + part["delay_s"], fault["strength"], part,
                                 part["delay_s"], target, ended_by)

    # --- operations

    def operate(self, do, target, at):
        """An operation ends the faults that it fits. Its opposite brings them back. Returns whether it was completed."""
        do, _, value = do.partition("=")
        if do == "set_water_temperature":
            self.cooling.change(at, float(value))
            return True
        if self.lines.of(target):
            return self._change_line(do, target, at)
        if do == "use_standby" and not any(self._works(other, at) for other in self.graph.standbys(target)):
            return True
        for effect in self.effects:
            if effect.target == target and {do, OPERATIONS[do]} & set(effect.ended_by):
                effect.switches += (at + effect.delay, do not in effect.ended_by),
        return True

    def _change_line(self, do, line, at):
        """The other line starts first. If it does not run well, everything stays as it is."""
        present = self.lines.replacement(line)
        if do == "use_main":
            other = present and (line, present)
        else:
            standby = next((name for name, status in self.graph.standbys(line).items() if status == "standby"), None)
            other = standby and not present and (standby, line)
        if do == "use_main" and not present:
            return True  # nothing was changed
        if not other or not all(self._works(part, at) for part in self.lines.of(other[0])) and do == "use_standby":
            return False
        self.lines.change(at, *other)
        return True

    def _works(self, resource, at):
        return not any(effect.resource == resource and effect.active(at) for effect in self.effects)

    def expect(self, operations, at, since, until, points):
        """Readings after some operations, if all goes on as it is now. Later events are not known."""
        other = copy.copy(self)
        other.effects = [replace(effect, until=math.inf) for effect in self.effects
                         if effect.since - effect.delay <= at < effect.until]
        other.lines = copy.copy(self.lines)
        for do, target in operations:
            other.operate(do, target, at)
        for resource, name in points:
            if self._sends_nothing(resource, at - self.start):
                continue
            interval = self.signals.known[resource][name].interval
            for moment in range(since - (since - self.start) % interval + interval, until + 1, interval):
                if not other._silenced(resource, moment):
                    yield resource, name, moment, other.value(resource, name, moment)

    # --- values

    def chance(self, at, *name):
        """Depends only on seed, name and time. So a run can stop and go on later with the same values."""
        return random.Random(":".join((str(self.seed), *name, str(at))))

    def _amount(self, resource, amount):
        """A number, or a share of a field of the resource."""
        if isinstance(amount, dict):
            return self.signals.resources[resource]["fields"][amount["field"]] * amount["share"]
        return amount

    def _usual(self, resource, metric, at):
        usual = self.usual[resource.split(":")[1]]["metrics"][metric]
        base = self._amount(resource, usual["usual"])
        phase = 2 * math.pi * ((at + 8 * 3600) % DAY - 6 * 3600) / DAY  # lowest at midnight, highest at noon
        value = base * (1 + usual["daily"] * math.sin(phase))
        value += base * usual["noise"] * self.chance(at, resource, metric).gauss(0, 1)
        if usual.get("day_to_day"):
            value *= 1 + usual["day_to_day"] * self.chance(at // DAY, resource, metric, "day").gauss(0, 1)
        if usual.get("follows"):
            value *= 1 + usual["follows"]["per_unit"] * self.value(resource, usual["follows"]["metric"], at)
        return value

    def value(self, resource, metric, at):
        usual = self.usual[resource.split(":")[1]]["metrics"][metric]
        if usual.get("from_flights"):
            return self.people.value(resource, metric, at)
        if usual.get("from_plant"):
            return self.cooling.value(resource, metric, at)
        if usual.get("needs_updates") and self.scenario.get("flight_updates") == "none":
            return 0
        if "standby" in usual and not self.lines.runs(resource, at):
            return usual["standby"]
        if usual.get("follows_baggage"):
            carried = self.lines.carries(resource, at)
            return self._own(carried, metric, at) if carried else usual["standby"]
        return self._own(resource, metric, at)

    def risen(self, resource, metric, at):
        """How far faults have raised something that is not a reading itself."""
        return sum(effect.strength * effect.risen(at, effect.content["metrics"][metric]["rise"]) for effect in self.effects
                   if effect.resource == resource and "rise" in effect.content.get("metrics", {}).get(metric, {}))

    def _own(self, resource, metric, at):
        """With the faults of the resource."""
        usual = self.usual[resource.split(":")[1]]["metrics"][metric]
        value = self._usual(resource, metric, at)
        for effect in self.effects:
            change = effect.content.get("metrics", {}).get(metric)
            if not change or effect.resource != resource:
                continue
            (how, amount), = change.items()
            if how == "rise":
                value += effect.strength * effect.risen(at, amount)
            elif effect.active(at):
                amount = self._amount(resource, amount)
                target = {"factor": value * amount, "add": value + amount, "to": amount}[how]
                value += effect.strength * (target - value)
        return round(min(max(value, 0), usual.get("highest", math.inf)), 2)

    def _sent(self, resource):
        """Its metrics without those that ACO calculates."""
        return [(name, metric) for name, metric in self.signals.known[resource].items() if not metric.calculated]

    def _counts(self, resource):
        return any(metric.get("from_flights") for metric in self.usual[resource.split(":")[1]]["metrics"].values())

    # --- events

    def _event(self, kind, source, at, **content):
        self.counted = at, self.counted[1] + 1 if self.counted[0] == at else 1
        return {"kind": kind, "id": f"{int(at)}-{self.counted[1]}", "source": source, "at": times.text(int(at)),
                **content}

    def _reading(self, resource, name, metric, at):
        return {"kind": "metric", "source": "readings", "resource": resource, "metric": name, "at": times.text(at),
                "value": self.value(resource, name, at), "unit": metric.unit, "quality": "good"}

    def sources(self, at, unreadable=()):
        """What each source covers. Changes are recorded for the whole airport."""
        own = [resource for resource in self.senders if resource not in self.collected]
        logging = [resource for resource in self.senders if resource in own or resource.startswith("it:")]
        sending = {source: own if source == "readings" else None if source == "changes" else logging for source in SOURCES}
        return [self._event("source", source, at, covers=[kind], resources=sending[source],
                            state="unreadable" if source in unreadable else "readable")
                for source, kind in SOURCES.items() if sending[source] or source == "changes"]

    def history(self, days, around):
        """Earlier values at the times of day that the run needs."""
        # All hours are needed to judge wear, and when the times of one day reach into the next.
        long = any(resource.startswith("mec:") for resource in self.collected) or self.end - self.start + 2 * around + 900 >= DAY
        for resource in self.senders:
            for name, metric in self._sent(resource):
                if not self.usual[resource.split(":")[1]]["metrics"][name].get("history", True):
                    continue
                if long:
                    for at in range(self.start - days * DAY - around, self.start, HISTORY_STEP):
                        yield self._reading(resource, name, metric, at)
                    continue
                for day in range(days, 0, -1):
                    begin = self.start - day * DAY - around
                    for at in range(begin, self.end - day * DAY + around + 900, HISTORY_STEP):
                        yield self._reading(resource, name, metric, at)

    def events(self, at):
        """Everything that happens in the step from this time on, without what is collected."""
        passed = at - self.start
        unreadable = {item["source"] for item in self.scenario["unreadable"] if self._during(item, passed)}
        yield from (event for event in self._all(at, passed)
                    if event["kind"] == "source" or event["source"] not in unreadable)

    def _all(self, at, passed):
        yield from self._announced(passed)
        for resource in self.senders:
            collected = resource in self.collected
            if collected and not resource.startswith("it:") or self._silent(resource, passed):
                continue
            for name, metric in () if collected else self._sent(resource):
                if passed % metric.interval == 0:
                    yield self._reading(resource, name, metric, at)
            if passed % LOG_EVERY == 0 and not self._counts(resource):
                yield self._event("log", "logs", at, resource=resource, level="info", text="running")
        for effect in self.effects:
            if effect.active(at) and effect.strength > 0 and not self._silent(effect.resource, passed):
                for log in effect.content.get("logs", []):
                    if (at - effect.since) % log["every_s"] == 0:
                        yield self._event("log", "logs", at, resource=effect.resource, level=log["level"],
                                          text=log["text"])
        if passed % TRACE_EVERY == 0 and self.scenario["traces"]:
            chains = self.scenario["traces"]
            yield from self._trace(chains[passed // TRACE_EVERY % len(chains)], at, passed)

    def present(self, resource, metric, at):
        """What a controller knows of one of its points now, or None."""
        return None if self._silent(resource, at - self.start) else self.value(resource, metric, at)

    def measured(self, resource, metric, at):
        """The same as its sensor gives it."""
        value, broken = self.present(resource, metric, at), self._broken(resource, metric, at)
        return broken["value"] if broken and value is not None else value

    def quality(self, resource, metric, at):
        """What a controller thinks of the value: good, uncertain or bad."""
        broken = self._broken(resource, metric, at)
        return broken["quality"] if broken else "good"

    def _broken(self, resource, metric, at):
        return next((item for item in self.scenario.get("sensors", ()) if (item["resource"], item["metric"]) == (resource, metric)
                     and self._during(item, at - self.start)), None)

    def total(self, resource, metric, at):
        """What a counter of a controller has counted by now: the sum of all values, each for one second. Or None."""
        if self._silent(resource, at - self.start):
            return None
        interval, first = self.signals.known[resource][metric].interval, self.start - COUNTED_BEFORE
        whole, part = int((at - first) // interval), (at - first) % interval
        with self.counting:
            sums = self.totals.setdefault((resource, metric), [0.0])
            while len(sums) <= whole:
                sums.append(sums[-1] + interval * self.value(resource, metric, first + len(sums) * interval))
            found = sums[whole]
        return found + (part * self.value(resource, metric, first + (whole + 1) * interval) if part else 0)

    def restarted(self, table, at):
        """When the counters of a controller last began again at 0, or None."""
        found = [self.start + item["at_minute"] * 60 for item in self._interfaces(table) if item["how"] == "restarted"]
        return max((since for since in found if since <= at), default=None)

    def trouble(self, table, at):
        """What is wrong with the interface of a controller now: silent, cut, denied or None."""
        if table["controller"] in self.senders and self._silent(table["controller"], at - self.start):
            return "silent"
        return next((item["how"] for item in self._interfaces(table)
                     if item["how"] != "restarted" and self._during(item, at - self.start)), None)

    def _interfaces(self, table):
        return [item for item in self.scenario["interfaces"] if item["controller"] == table["controller"]
                and item.get("protocol", table["protocol"]) == table["protocol"]]

    def connected(self, at):
        """Whether ACO can be reached from the collection points."""
        return not any(self._during(item, at - self.start) for item in self.scenario["connection_lost"])

    def _silent(self, resource, passed):
        return self._sends_nothing(resource, passed) or self._silenced(resource, self.start + passed)

    def _silenced(self, resource, at):
        """By a fault, so that an action can end it."""
        return any(effect.resource == resource and effect.content.get("silent") and effect.active(at)
                   for effect in self.effects)

    def _sends_nothing(self, resource, passed):
        """By the plan of the scenario."""
        return any(item["resource"] == resource and self._during(item, passed) for item in self.scenario["silent"])

    @staticmethod
    def _during(item, passed):
        return item["at_minute"] * 60 <= passed < (item["at_minute"] + item.get("minutes", math.inf)) * 60

    def _announced(self, passed):
        """Changes, alerts of other systems, and sources that stop or start to be readable."""
        at = self.start + passed
        for kind, place in (("change", "changes"), ("alert", "alerts")):
            for item in self.scenario[place]:
                if round(item["at_minute"] * 60) // self.step * self.step == passed:
                    yield self._event(kind, place, at, resource=item["resource"], text=item["text"],
                                      **{name: item[name] for name in ("setting", "before", "after") if name in item})
        for item in self.scenario["unreadable"]:
            # A source announces itself in the first step of an outage and in the first step after it.
            now, before = self._during(item, passed), self._during(item, passed - self.step)
            if now != before:
                unreadable = [item["source"]] if now else []
                yield from (event for event in self.sources(at, unreadable) if event["source"] == item["source"])

    def _trace(self, chain, at, passed):
        """One request through a chain of resources. Each span contains the next one."""
        if any(self._silent(resource, passed) for resource in chain):
            return
        own = []
        for resource in chain:
            usual = self.usual[resource.split(":")[1]]["own_ms"]
            extra = sum(effect.strength * effect.content.get("own_ms", 0) for effect in self.effects
                        if effect.resource == resource and effect.active(at))
            own.append((usual + extra) * self.chance(at, resource, "own_ms").uniform(0.8, 1.2))
        parent, name = None, f"request-{passed // TRACE_EVERY}"
        for place, resource in enumerate(chain):
            span = self._event("trace", "traces", at, resource=resource, trace=name, parent=parent,
                               duration_ms=round(sum(own[place:]), 1))
            parent = span["id"]
            yield span
