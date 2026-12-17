"""Invents a flight plan for a scenario: aircraft that arrive, stay at a gate for their turn, and leave as another flight.
The same scenario and seed always give the same flights and delays."""
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, read_json

HOUR, DAY = 3600, 86400
BEFORE, AFTER = 3 * HOUR, DAY + HOUR  # the plan is longer than the run, so that the hours around it are known
EARLIER = 12 * HOUR  # aircraft that arrived this long before the plan can still be at their gates in it
EVERY = 300  # seconds between two updates
MORNING = 2 * HOUR  # aircraft that stayed overnight leave within this time after the closed hours
SHORTEST = 0.75  # share of its turn time that an aircraft needs at least at the gate after a late arrival
BELT = (600, 2700)  # an arrival's bags on a reclaim belt, from landing
LOADS = ("low", "normal", "peak")


def read_pattern(folder):
    """How many movements each load stands for, how many are delayed, the aircraft and the closed hours."""
    problems = []
    content = read_json(Path(folder) / "flights.json", problems)
    found = content.get("simulated") if isinstance(content, dict) else None
    aircraft, closed = (found.get("aircraft"), found.get("closed")) if isinstance(found, dict) else (None, None)
    if not problems and not (
            isinstance(found, dict) and isinstance(found.get("flights_per_hour"), dict)
            and all(isinstance(found["flights_per_hour"].get(load), int) and found["flights_per_hour"][load] > 0
                    for load in LOADS)
            and is_number(found.get("delayed_share")) and 0 <= found["delayed_share"] <= 1
            and isinstance(found.get("arrive_through"), str)
            and isinstance(aircraft, list) and aircraft and all(
                isinstance(item, dict) and isinstance(item.get("seats"), int) and item["seats"] > 0
                and is_number(item.get("turn_minutes")) and item["turn_minutes"] >= 20 for item in aircraft)
            and isinstance(closed, dict) and all(isinstance(closed.get(name), int) and 0 <= closed[name] < 24
                                                 for name in ("from_hour", "until_hour"))):
        problems.append(problem("refused.bad_type_file", file="flights.json", item="simulated"))
    if problems:
        raise Refused(*problems)
    return found


class Plan:
    """since and until in seconds, the flights, and the changes (time, number, field, value) that follow.

    The movements of each hour follow its load, as before; nothing lands or leaves in the closed hours. Each departure is
    then flown by the aircraft that landed first among those that have stood at least their turn time, so that an aircraft
    arrives, stays at one gate and leaves as the next flight number ("turn" links the two). The first departures of a
    morning are flown by aircraft that landed the evening before and stayed overnight.
    """

    def __init__(self, pattern, periods, start, end, resources, chance, more=(), offset=0):
        """periods: (minute, load), the first one also counts before it; chance: random numbers for a name;
        more: flights of a scenario in addition to these; offset: of the airport's time from UTC, in seconds."""
        self.since, self.until = start // HOUR * HOUR - BEFORE, end // HOUR * HOUR + AFTER
        self.pattern, self.offset = pattern, offset
        places = {kind: [name for name, item in sorted(resources.items())
                         if item["type"] == kind and item["status"] in (None, "in_service")]
                  for kind in ("gate", "baggage-belt")}
        self.flights, self.changes, self.taken = [], [], {}
        if not all(places.values()):
            return
        arrivals, departures = [], []
        for hour in range(self.since - EARLIER, self.until, HOUR):
            load = [load for minute, load in periods if minute * 60 <= max(hour - start, periods[0][0] * 60)][-1]
            count = pattern["flights_per_hour"][load]
            for place in range(count):
                random = chance(hour + place, "flight")
                planned = min(hour + round((place + random.random()) * 60 / count) * 60, hour + HOUR - 60)
                if not self._closed(planned):
                    (arrivals if (hour // HOUR + place) % 2 else departures).append((planned, random))
        turns, waiting = [], []
        for planned, random in arrivals:
            size = random.choice(pattern["aircraft"])
            waiting.append({"arrival": {"planned": planned, "passengers": self._load(size, random)}, "size": size, "random": random})
        for planned, random in departures:
            ready = next((turn for turn in waiting if turn["arrival"]["planned"] + turn["size"]["turn_minutes"] * 60 <= planned), None)
            if ready:
                waiting.remove(ready)
            else:  # an aircraft that was here before the plan
                size = random.choice(pattern["aircraft"])
                ready = {"arrival": None, "size": size, "random": random}
            ready["departure"] = {"planned": planned, "passengers": self._load(ready["size"], random)}
            turns.append(ready)
        turns += [{**turn, "departure": None} for turn in waiting]  # aircraft that stay beyond the plan
        for group in more:
            turns += self._group(group, start, chance)
        for turn in turns:
            self._delay(turn, turn.get("delay"))
        # only aircraft that are here at some time of the plan
        def here(turn):
            return ((turn["arrival"] or turn["departure"])["expected"] < self.until + HOUR
                    and (turn["departure"] or turn["arrival"])["expected"] > self.since - HOUR)
        turns = sorted(filter(here, turns), key=lambda turn: ((turn["arrival"] or turn["departure"])["planned"], turn.get("area") or ""))
        for number, turn in enumerate(turns):
            self._place(turn, places, resources, number)
        self.changes.sort()

    @staticmethod
    def _load(size, random):
        return round(size["seats"] * random.uniform(0.6, 0.95))

    def _closed(self, at):
        hour = (at + self.offset) % DAY // HOUR
        since, until = self.pattern["closed"]["from_hour"], self.pattern["closed"]["until_hour"]
        return since <= hour < until if since <= until else hour >= since or hour < until

    def _opens(self, at):
        """When the closed hours that include this time end."""
        while self._closed(at):
            at = (at + self.offset) // HOUR * HOUR + HOUR - self.offset
        return at

    def _delay(self, turn, given=None):
        """Delays of the arrival and the departure, and when they become known. A late arrival delays its departure.

        given: (kind of flight, minutes, when it becomes known) instead of chance."""
        random, told = turn["random"], {}
        for name in ("arrival", "departure"):
            flight = turn[name]
            if flight is None:
                continue
            flight["expected"] = flight["planned"]
            if given and given[0] == name:
                flight["expected"] += given[1]
                told[name] = given[2]
            elif not given and random.random() < self.pattern["delayed_share"]:
                flight["expected"] += random.randrange(15, 61, 5) * 60
                told[name] = flight["planned"] - random.randrange(30, 121, 5) * 60
        arrival, departure = turn["arrival"], turn["departure"]
        if not (arrival and departure):
            turn["told"] = told
            return
        shortest = arrival["expected"] + round(turn["size"]["turn_minutes"] * 60 * SHORTEST / 300) * 300
        if departure["expected"] < shortest:
            departure["expected"] = shortest
            told["departure"] = min(told.get("arrival", departure["planned"]), told.get("departure", departure["planned"]))
        if self._closed(departure["expected"]):  # too late to leave tonight: it leaves when the airport opens
            departure["expected"] = self._opens(departure["expected"]) + random.randrange(0, MORNING, 300)
            told.setdefault("departure", told.get("arrival", departure["planned"] - HOUR))
        turn["told"] = told

    def _group(self, group, start, chance):
        """Aircraft one after the other at the gates of one area, whose flights of the given kind have the same delay."""
        found = []
        for place in range(group["count"]):
            minute = group["from_minute"] + place * (group["until_minute"] - group["from_minute"]) / group["count"]
            at, random = start + round(minute) * 60, chance(start + round(minute) * 60, f"group {group['area']} {place}")
            size = max(self.pattern["aircraft"], key=lambda item: item["seats"])
            turn = round(size["turn_minutes"] * 60)
            landing, leaving = (at - turn, at) if group["flight"] == "departure" else (at, at + turn)
            found.append({"arrival": {"planned": landing, "passengers": self._load(size, random)},
                          "departure": {"planned": leaving, "passengers": self._load(size, random)},
                          "size": size, "random": random, "area": group["area"]})
            found[-1][group["flight"]]["passengers"] = group["passengers"]
            delay = group.get("delay")
            found[-1]["delay"] = (group["flight"], round(delay["minutes"] * 60), start + round(delay["at_minute"] * 60)) if delay \
                else (group["flight"], 0, at)
        return found

    def _place(self, turn, places, resources, place):
        """Numbers, a gate for the whole turn and a belt for the bags of the arrival."""
        arrival, departure, random = turn["arrival"], turn["departure"], turn["random"]
        numbers = f"SMP{1001 + 2 * place}", f"SMP{1002 + 2 * place}"
        gates = [gate for gate in places["gate"] if turn.get("area") in (None, resources[gate]["location"])]
        alone = {"arrival": (0, 1800), "departure": (-2700, 0)}  # at the gate without the other flight
        first, last = arrival or departure, departure or arrival
        span = (min(first["planned"], first["expected"]) + (0 if arrival else alone["departure"][0]),
                max(last["planned"], last["expected"]) + (0 if departure else alone["arrival"][1]))
        gate = self._free(gates, span, random)
        belt = arrival and self._free(places["baggage-belt"], (arrival["expected"] + BELT[0], arrival["expected"] + BELT[1]), random)
        for (name, flight), number, other in zip((("arrival", arrival), ("departure", departure)), numbers, reversed(numbers)):
            if flight is None:
                continue
            self.flights.append({"number": number, "kind": name, "planned": flight["planned"], "gate": gate,
                                 "belt": belt if name == "arrival" else None, "passengers": flight["passengers"],
                                 "turn": other if arrival and departure else None})
            if flight["expected"] != flight["planned"]:
                self.changes.append((turn["told"].get(name, flight["planned"] - HOUR), number, "expected", flight["expected"]))

    def _free(self, choices, span, random):
        """A place that nothing else uses in this time, or the one used least."""
        found = min(random.sample(choices, len(choices)),
                    key=lambda name: sum(one < span[1] and other > span[0] for one, other in self.taken.get(name, ())))
        self.taken.setdefault(found, []).append(span)
        return found
