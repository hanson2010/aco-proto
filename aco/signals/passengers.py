"""People in the areas: the latest counts, and a forecast for the next 30 minutes from the flight plan."""
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, read_json

AHEAD, STEP, DAY = 1800, 300, 86400
PIER = "pier"  # the area in which the gate of the flight is
USUAL_SHARE, USUAL_LEAST = 0.25, 50  # of the range, while too little is known about earlier forecasts
SURE = 0.9  # share of the earlier errors that the range covers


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
    """now: function that gives the present time of a run; expected: what sends data in a run."""

    def __init__(self, store, folder, resources, counters, flights, readings, expected, now):
        self.store, self.resources, self.flights, self.readings = store, resources, flights, readings
        self.expected, self.now = expected, now
        self.stays = read_stays(folder, resources)
        self.longest = max((abs(minute) for stay in self.stays for minute in (*stay["enters"], *stay["leaves"])), default=0)
        self.counters = sorted(name for name in counters if resources[name]["location"])
        self.last = {}  # run -> time of its last forecast

    def areas(self, run):
        """Area -> metric -> (counter, interval), of the counters that send data in the run."""
        found, present = {}, self.expected(run)
        for counter in self.counters:
            for name, metric in present.get(counter, {}).items():
                found.setdefault(self.resources[counter]["location"], {})[name] = counter, metric.interval
        return found

    def count(self, run, place, at):
        """The newest reading of a counter that is not missing at this time, or None."""
        (counter, interval), metric = place
        found = [item for item in self.readings(run, counter, metric, at - 3 * interval + 1, at) if item.quality != 2]
        return found[-1] if found else None

    def present(self, run):
        """Area -> metric -> value, or None when it is unknown, and the time of the newest count."""
        now, found = self.now(run), {}
        for area, metrics in self.areas(run).items():
            values = {name: self.count(run, (place, name), now) for name, place in metrics.items()}
            counter, _ = metrics.get("people", next(iter(metrics.values())))
            last = [item.at for item in self.readings(run, counter, "people", now - DAY, now) if item.quality != 2]
            found[area] = {**{name: item and item.value for name, item in values.items()}, "at": last[-1] if last else None}
        return found

    # --- forecast

    def _flights(self, run, since, until):
        wide = self.longest * 60
        changed = {row["number"]: row["at"] for row in self.store.rows(
            "SELECT number, max(at) AS at FROM signals_flight_change WHERE run = ? AND field = 'expected' GROUP BY number", run)}
        return [{**item, "changed": changed.get(item["number"])}
                for item in self.flights.between(run, since - wide, until + wide + 1)]

    def _value(self, flights, area, at):
        return sum(flight["passengers"] * inside(self.stays, self.resources, flight, area, at) for flight in flights)

    def expected_people(self, run, moments, areas):
        """Time -> area -> people by the flight plan, also further ahead than the forecast. None without up-to-date data."""
        plan = self.flights.plan(run)
        if not plan or plan["old"]:
            return None
        flights = self._flights(run, min(moments), max(moments))
        return {at: {area: self._value(flights, area, at) for area in areas} for at in moments}

    def make(self, run):
        """Area -> state (known, unsure or old), and value with range for every 5 minutes of the next 30.

        The times are full 5 minutes, like those of the counts.
        """
        now, plan, found = self.now(run) // STEP * STEP, self.flights.plan(run), {}
        present = self.present(run)
        if not plan or plan["old"]:
            return {area: {"state": "old", "values": []} for area in present}
        flights = self._flights(run, now, now + AHEAD)
        for area, values in present.items():
            width = self._width(run, area, now)
            expected = []
            for at in range(now + STEP, now + AHEAD + 1, STEP):
                value = self._value(flights, area, at)
                spread = max(USUAL_LEAST, USUAL_SHARE * value) if width is None else width
                expected.append({"at": at, "value": round(value), "low": round(max(0, value - spread)),
                                 "high": round(value + spread)})
            before = self.store.rows("SELECT * FROM signals_forecast WHERE run = ? AND area = ? AND at <= ?"
                                     " ORDER BY at DESC LIMIT 1", run, area, now)
            count = values.get("people")
            unsure = count is not None and before and before[0]["at"] > now - STEP \
                and not before[0]["low"] <= count <= before[0]["high"]
            found[area] = {"state": "unsure" if unsure else "known", "assumed": width is None, "values": expected}
        return found

    def step(self, run):
        """Keeps the forecast for the end of the time, every 5 minutes. Returns all forecasts, or None between them."""
        now = self.now(run) // STEP
        if self.last.get(run) == now or not self.areas(run):
            return None
        self.last[run] = now
        found = self.make(run)
        with self.store.change():
            for area, item in found.items():
                if item["values"]:
                    last = item["values"][-1]
                    self.store.db.execute("INSERT OR IGNORE INTO signals_forecast VALUES (?, ?, ?, ?, ?, ?)",
                                          (run, area, last["at"], last["value"], last["low"], last["high"]))
        return found

    def _errors(self, run, area, now):
        """(forecast, count) of every forecast of the last day whose time has come."""
        place = self.areas(run)[area].get("people")
        if not place:
            return []
        counts = {item.at // STEP * STEP: item.value for item in self.readings(run, place[0], "people", now - DAY, now) if item.quality != 2}
        return [(row, counts[row["at"]]) for row in self.store.rows(
            "SELECT * FROM signals_forecast WHERE run = ? AND area = ? AND at > ? AND at <= ? ORDER BY at",
            run, area, now - DAY, now) if row["at"] in counts]

    def _width(self, run, area, now):
        """Half of the range from the errors of one day, or None."""
        found = self._errors(run, area, now)
        if len(found) < DAY // STEP * SURE:
            return None
        errors = sorted(abs(row["value"] - count) for row, count in found)
        return errors[min(len(errors) - 1, int(len(errors) * SURE))]

    def accuracy(self, run, area):
        """How good the forecasts of the last day were, or None."""
        found = self._errors(run, area, self.now(run))
        if not found:
            return None
        return {"count": len(found), "error": round(sum(abs(row["value"] - count) for row, count in found) / len(found)),
                "inside": round(100 * sum(row["low"] <= count <= row["high"] for row, count in found) / len(found))}

    def involved(self, run, area, at, most=3):
        """The flights with most passengers in the area at this time."""
        shares = [(round(flight["passengers"] * inside(self.stays, self.resources, flight, area, at)), flight)
                  for flight in self._flights(run, at, at)]
        shares.sort(key=lambda item: (-item[0], item[1]["number"]))
        return [{**self.flights.shown({name: value for name, value in flight.items() if name != "changed"}, self.now(run)),
                 "people": people} for people, flight in shares[:most] if people]
