"""Invents a flight plan for a scenario. The same scenario and seed always give the same flights and delays."""
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, read_json

HOUR, DAY = 3600, 86400
BEFORE, AFTER = 3 * HOUR, DAY + HOUR  # the plan is longer than the run, so that the hours around it are known
EVERY = 300  # seconds between two updates
SEATS = (150, 180, 220, 300)
# A gate or belt gets no second flight in this time, if another one is free.
NEEDED_S = {("arrival", "gate"): (0, 1800), ("departure", "gate"): (-2700, 0), ("arrival", "baggage-belt"): (600, 2700)}
LOADS = ("low", "normal", "peak")


def read_pattern(folder):
    """How many flights each load stands for, and how many are delayed."""
    problems = []
    content = read_json(Path(folder) / "flights.json", problems)
    found = content.get("simulated") if isinstance(content, dict) else None
    if not problems and not (
            isinstance(found, dict) and isinstance(found.get("flights_per_hour"), dict)
            and all(isinstance(found["flights_per_hour"].get(load), int) and found["flights_per_hour"][load] > 0
                    for load in LOADS)
            and is_number(found.get("delayed_share")) and 0 <= found["delayed_share"] <= 1
            and isinstance(found.get("arrive_through"), str)):
        problems.append(problem("refused.bad_type_file", file="flights.json", item="simulated"))
    if problems:
        raise Refused(*problems)
    return found


class Plan:
    """since and until in seconds, the flights, and the changes (time, number, field, value) that follow."""

    def __init__(self, pattern, periods, start, end, resources, chance, more=()):
        """periods: (minute, load), the first one also counts before it; chance: random numbers for a name.

        more: flights of a scenario in addition to these.
        """
        self.since, self.until = start // HOUR * HOUR - BEFORE, end // HOUR * HOUR + AFTER
        places = {kind: [name for name, item in sorted(resources.items())
                         if item["type"] == kind and item["status"] in (None, "in_service")]
                  for kind in ("gate", "baggage-belt")}
        self.taken = {}
        self.flights, self.changes = [], []
        if not all(places.values()):
            return
        for hour in range(self.since, self.until, HOUR):
            load = [load for minute, load in periods if minute * 60 <= max(hour - start, periods[0][0] * 60)][-1]
            count = pattern["flights_per_hour"][load]
            for place in range(count):
                self._add(hour, place, count, places, pattern, chance(hour + place, "flight"))
        for group in more:
            self._add_group(group, start, resources, places, chance)
        self.changes.sort()

    def _add(self, hour, place, count, places, pattern, random):
        kind = "arrival" if (hour // HOUR + place) % 2 else "departure"
        planned = hour + round((place + random.random()) * 60 / count) * 60
        planned = min(planned, hour + HOUR - 60)
        number = f"SMP{1001 + len(self.flights)}"
        expected = planned
        if random.random() < pattern["delayed_share"]:
            expected += random.randrange(15, 61, 5) * 60
            self.changes.append((planned - random.randrange(30, 121, 5) * 60, number, "expected", expected))

        self._append(number, kind, planned, expected, places, random,
                     lambda: round(random.choice(SEATS) * random.uniform(0.6, 0.95)))

    def _add_group(self, group, start, resources, places, chance):
        """Flights one after the other at the gates of one area, all with the same delay."""
        places = {**places, "gate": [gate for gate in places["gate"] if resources[gate]["location"] == group["area"]]}
        for place in range(group["count"]):
            minute = group["from_minute"] + place * (group["until_minute"] - group["from_minute"]) / group["count"]
            planned = expected = start + round(minute) * 60
            number, delay = f"SMP{1001 + len(self.flights)}", group.get("delay")
            if delay:
                expected += round(delay["minutes"] * 60)
                self.changes.append((start + round(delay["at_minute"] * 60), number, "expected", expected))
            self._append(number, group["flight"], planned, expected, places, chance(planned, number),
                         lambda: group["passengers"])

    def _append(self, number, kind, planned, expected, places, random, passengers):
        def free(kind_of_place):
            since, until = NEEDED_S[kind, kind_of_place]
            span = min(planned, expected) + since, expected + until
            choice = random.sample(places[kind_of_place], len(places[kind_of_place]))
            # Without a free place, the one that is used least at this time.
            found = min(choice, key=lambda name: sum(one < span[1] and other > span[0]
                                                     for one, other in self.taken.get(name, ())))
            self.taken.setdefault(found, []).append(span)
            return found

        self.flights.append({"number": number, "kind": kind, "planned": planned, "gate": free("gate"),
                             "belt": free("baggage-belt") if kind == "arrival" else None, "passengers": passengers()})
