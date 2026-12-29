"""People in the areas, now and in the next 30 minutes: an estimate from the flight plan. Nobody is counted."""
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, read_json

AHEAD, STEP = 1800, 300
PIER = "pier"  # the area in which the gate of the flight is
KEPT = 2000  # times whose estimate is remembered


def part(minute, since, until):
    """How many of the people have passed a moment that each of them reaches between since and until."""
    return min(1, max(0, (minute - since) / (until - since)))


def read_stays(folder, resources):
    """When the passengers of a flight enter and leave an area, in minutes from its time."""
    problems = []
    content = read_json(Path(folder) / "flights.json", problems)
    stays = content.get("stays") if isinstance(content, dict) else None

    def span(value):
        return isinstance(value, list) and len(value) == 2 and all(map(is_number, value)) and value[0] < value[1]

    if not problems and not isinstance(stays, list):
        problems.append(problem("refused.bad_type_file", file="flights.json", item="stays"))
    elif not problems:
        problems += [problem("refused.bad_type_file", file="flights.json", item=f"stays {number}")
                     for number, item in enumerate(stays, 1) if not (
                         isinstance(item, dict) and set(item) == {"flight", "area", "enters", "leaves"}
                         and item["flight"] in ("arrival", "departure")
                         and (item["area"] == PIER or item["area"] in resources)
                         and span(item["enters"]) and span(item["leaves"])
                         and item["enters"][0] <= item["leaves"][0] and item["enters"][1] <= item["leaves"][1])]
    if problems:
        raise Refused(*problems)
    return stays


def inside(stays, resources, flight, area, at):
    """The share of the passengers of a flight who are in the area.

    flight: kind, gate, planned, expected, and changed: when the present time became known, or None. Who was already on
    the way then comes at the planned time.
    """
    found = 0
    for stay in stays:
        place = resources[flight["gate"]]["location"] if stay["area"] == PIER else stay["area"]
        if stay["flight"] != flight["kind"] or place != area:
            continue
        begin = flight["expected"]
        if flight["changed"] is not None and flight["changed"] > flight["planned"] + stay["enters"][0] * 60:
            begin = min(begin, flight["planned"])
        found += max(0, part((at - begin) / 60, *stay["enters"]) - part((at - flight["expected"]) / 60, *stay["leaves"]))
    return found


class Passengers:
    """now: function that gives the present time of a run."""

    def __init__(self, store, folder, resources, flights, now):
        self.store, self.resources, self.flights, self.now = store, resources, flights, now
        self.stays = read_stays(folder, resources)
        self.longest = max((abs(minute) for stay in self.stays for minute in (*stay["enters"], *stay["leaves"])), default=0)
        piers = {resources[gate]["location"] for gate in flights.equipment}
        self.areas = sorted({area for stay in self.stays for area in (piers if stay["area"] == PIER else [stay["area"]])})
        self.known = {}  # (run, state of its flights) -> time -> area -> people

    def _flights(self, run, since, until):
        wide = self.longest * 60
        changed = {row["number"]: row["at"] for row in self.store.rows(
            "SELECT number, max(at) AS at FROM signals_flight_change WHERE run = ? AND field = 'expected' GROUP BY number", run)}
        return [{**item, "changed": changed.get(item["number"])}
                for item in self.flights.between(run, since - wide, until + wide + 1)]

    def _estimate(self, run, moments):
        """Time -> area -> people by the flight plan, however old it is."""
        state = tuple(self.store.rows("SELECT (SELECT count(*) FROM signals_flight WHERE run = ?1),"
                                      " (SELECT count(*) FROM signals_flight_change WHERE run = ?1)", run)[0])
        if (run, state) not in self.known or len(self.known[run, state]) > KEPT:
            self.known = {(run, state): {}}
        known = self.known[run, state]
        missing = [at for at in moments if at not in known]
        if missing:
            flights = self._flights(run, min(missing), max(missing))
            for at in missing:
                known[at] = {area: sum(flight["passengers"] * inside(self.stays, self.resources, flight, area, at)
                                       for flight in flights) for area in self.areas}
        return {at: known[at] for at in moments}

    def expected_people(self, run, moments, areas):
        """Time -> area -> people, also further ahead than the forecast. None without up-to-date data."""
        plan = self.flights.plan(run)
        if not plan or plan["old"]:
            return None
        return {at: {area: people.get(area, 0) for area in areas} for at, people in self._estimate(run, list(moments)).items()}

    def at(self, run, at):
        """Area -> people at a time up to now. Empty without a flight plan, None for each when its data was old then."""
        plan = self.flights.plan(run)
        if not plan:
            return {}
        if at - plan["confirmed"] > self.flights.settings["old_after_minutes"] * 60:
            return dict.fromkeys(self.areas)
        return self._estimate(run, [at])[at]

    def make(self, run):
        """Area -> people at every full 5 minutes of the next 30. Empty without up-to-date data."""
        now, plan = self.now(run) // STEP * STEP, self.flights.plan(run)
        if not plan or plan["old"]:
            return {}
        found = self._estimate(run, range(now + STEP, now + AHEAD + 1, STEP)).values()
        return {area: [round(people[area]) for people in found] for area in self.areas}
