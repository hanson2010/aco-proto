"""The flight plan: how busy the airport is, what each flight needs, and when nobody needs a resource."""
from pathlib import Path

from ..pkg import times
from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, read_json, read_numbers

HOUR, DAY = 3600, 86400
KINDS = ("arrival", "departure")
PLACES = {"gate": "gate", "belt": "baggage-belt"}  # what a flight is planned at -> its resource type
SETTINGS = ("load.normal_from", "load.peak_from", "old_after_minutes")
FIELDS = {"flight", "needs", "from_minute", "until_minute", "area", "unless"}


class Flights:
    """now: function that gives the present time of a run."""

    def __init__(self, store, folder, resources, zone, now):
        self.store, self.resources, self.zone, self.now = store, resources, zone, now
        path, problems = Path(folder) / "flights.json", []
        self.settings = read_numbers(path, SETTINGS, problems)
        content = {} if problems else read_json(path, problems)
        needs = content.get("needs") if isinstance(content, dict) else None
        if not problems and not isinstance(needs, list):
            problems.append(problem("refused.bad_type_file", file=path.name, item="needs"))
        elif not problems and not resources:
            problems.append(problem("refused.no_resources"))
        elif not problems:
            problems += [problem("refused.bad_type_file", file=path.name, item=f"needs {number}")
                         for number, item in enumerate(needs, 1) if not self._fits(item)]
        if problems:
            raise Refused(*problems)
        self.needs = needs
        self.equipment = {}  # gate -> itself and what is there
        for identifier, item in resources.items():
            if item["type"] == PLACES["gate"]:
                self.equipment.setdefault(identifier, set()).add(identifier)
            elif (resources.get(item["location"]) or {}).get("type") == PLACES["gate"]:
                self.equipment.setdefault(item["location"], set()).add(identifier)

    def _fits(self, item):
        return (isinstance(item, dict) and not set(item) - FIELDS and item.get("flight") in KINDS
                and (item.get("needs") in PLACES or item.get("needs") in self.resources)
                and item.get("area") in (None, *self.resources) and item.get("unless") in (None, *PLACES)
                and is_number(item.get("from_minute")) and is_number(item.get("until_minute"))
                and item["from_minute"] < item["until_minute"])

    # --- taking in

    def set_plan(self, run, since, until, flights, confirmed):
        """flights: number, kind, planned, gate, belt, passengers and turn (the other flight of the aircraft) of each."""
        with self.store.change():
            self.store.db.execute("INSERT INTO signals_flight_plan VALUES (?, ?, ?, ?)", (run, since, until, confirmed))
            self.store.db.executemany(
                "INSERT INTO signals_flight VALUES (:run, :number, :kind, :planned, :planned, :gate, :belt, :passengers, :turn)",
                [{"run": run, "turn": None, **item} for item in flights])

    def update(self, run, confirmed, changes=()):
        """The plan as it was at this time. changes: (time, flight number, field, new value)."""
        with self.store.change():
            for at, number, field, value in changes:
                if field not in ("expected", "gate", "belt"):
                    raise ValueError(field)
                before = self.store.rows(f"SELECT {field} FROM signals_flight WHERE run = ? AND number = ?",
                                         run, number)[0][0]
                if before != value:
                    self.store.db.execute(f"UPDATE signals_flight SET {field} = ? WHERE run = ? AND number = ?",
                                          (value, run, number))
                    self.store.db.execute("INSERT INTO signals_flight_change VALUES (?, ?, ?, ?, ?, ?)",
                                          (run, number, at, field, before, value))
            self.store.db.execute("UPDATE signals_flight_plan SET confirmed = max(confirmed, ?) WHERE run = ?",
                                  (confirmed, run))

    # --- reading

    def plan(self, run):
        """since, until and confirmed in seconds, and whether the data is old; None without a plan."""
        found = self.store.rows("SELECT * FROM signals_flight_plan WHERE run = ?", run)
        return {**dict(found[0]), "old": self.now(run) - found[0]["confirmed"] > self.settings["old_after_minutes"] * 60} \
            if found else None

    def between(self, run, since, until, gate=None, belt=None):
        return [dict(row) for row in self.store.rows(
            "SELECT * FROM signals_flight WHERE run = ?1 AND expected >= ?2 AND expected < ?3"
            " AND (?4 IS NULL OR gate = ?4) AND (?5 IS NULL OR belt = ?5) ORDER BY expected, number",
            run, since, until, gate, belt)]

    def one(self, run, number):
        found = self.store.rows("SELECT * FROM signals_flight WHERE run = ? AND number = ?", run, number)
        if not found:
            raise Refused(problem("refused.unknown_flight", number=number))
        changes = self.store.rows("SELECT * FROM signals_flight_change WHERE run = ? AND number = ? ORDER BY at, rowid",
                                  run, number)

        def value(row, name):
            return times.text(row[name]) if row["field"] == "expected" else row[name]

        return {**self.shown(dict(found[0]), self.now(run)), "changes": [
            {"at": times.text(row["at"]), "field": row["field"], "before": value(row, "before"),
             "after": value(row, "after")} for row in changes]}

    @staticmethod
    def shown(flight, now):
        state = ("landed" if flight["kind"] == "arrival" else "departed") if flight["expected"] <= now else \
            "delayed" if flight["expected"] > flight["planned"] else "on_time"
        return {"number": flight["number"], "kind": flight["kind"], "state": state,
                "planned": times.text(flight["planned"]), "expected": times.text(flight["expected"]),
                "gate": flight["gate"], "belt": flight["belt"], "passengers": flight["passengers"], "turn": flight.get("turn")}

    # --- load

    def _hour(self, at):
        """Beginning of the full hour of the airport."""
        offset = round(self.zone.utcoffset(None).total_seconds())
        return (at + offset) // HOUR * HOUR - offset

    def loads(self, run, since, until):
        """(hour, load) of every full hour of the plan."""
        plan = self.plan(run)
        if not plan or plan["old"]:
            return []
        first, last = max(self._hour(since), plan["since"]), min(until, plan["until"])
        counts = dict.fromkeys(range(first, last, HOUR), 0)
        for flight in self.between(run, first, first + len(counts) * HOUR):
            counts[self._hour(flight["expected"])] += 1
        return [(hour, "peak" if count >= self.settings["load.peak_from"] else
                 "normal" if count >= self.settings["load.normal_from"] else "low") for hour, count in counts.items()]

    def load(self, run, at):
        found = self.loads(run, at, at + 1)
        return found[0][1] if found else "unknown"

    def later_loads(self, run, at):
        found = self.loads(run, at, 2**62)
        return [(hour, load) for (_, before), (hour, load) in zip(found, found[1:]) if load != before]

    # --- needs

    def used(self, run, hits, since, until):
        """(from, until, flight, what it needs) when flights need one of these resources in this time."""
        places = {"gate": {gate for gate, there in self.equipment.items() if there & hits},
                  "belt": {item for item in hits if self.resources[item]["type"] == PLACES["belt"]}}
        fitting = [need for need in self.needs if (need["needs"] in hits or places.get(need["needs"]))
                   and not (need.get("unless") and places[need["unless"]])]
        if not fitting:
            return []
        wide = max(max(abs(need["from_minute"]), abs(need["until_minute"])) for need in fitting) * 60
        found = []
        for flight in self.between(run, since - wide, until + wide + 1):
            for need in fitting:
                place = need["needs"]
                begin, end = (flight["expected"] + round(need[name] * 60) for name in ("from_minute", "until_minute"))
                if (need["flight"] == flight["kind"] and begin < until and end > since
                        and (place not in PLACES or flight[place] in places[place])
                        and need.get("area") in (None, self.resources[flight["gate"]]["location"])):
                    found.append((begin, end, flight, flight[place] if place in PLACES else place))
        return found

    def turns(self, run, since, until):
        """The aircraft at gates in this time: gate, since, until, and the arrival and departure (each one or None).

        An aircraft stands at its gate from its arrival to its departure. A flight without the other one of its turn, as in
        runs before turns, stands there as long as the flight needs the gate."""
        found = [{"gate": row["gate"], "since": row["landed"], "until": row["left"],
                  "arrival": self._row(row, "a_"), "departure": self._row(row, "d_")} for row in self.store.rows(
            "SELECT a.gate, a.expected AS landed, d.expected AS left,"
            " a.number AS a_number, a.kind AS a_kind, a.planned AS a_planned, a.expected AS a_expected, a.gate AS a_gate,"
            " a.belt AS a_belt, a.passengers AS a_passengers, a.turn AS a_turn,"
            " d.number AS d_number, d.kind AS d_kind, d.planned AS d_planned, d.expected AS d_expected, d.gate AS d_gate,"
            " d.belt AS d_belt, d.passengers AS d_passengers, d.turn AS d_turn"
            " FROM signals_flight a JOIN signals_flight d ON d.run = a.run AND d.number = a.turn"
            " WHERE a.run = ?1 AND a.kind = 'arrival' AND a.expected < ?3 AND d.expected > ?2"
            " ORDER BY a.gate, a.expected", run, since, until)]
        alone = {need["flight"]: (need["from_minute"] * 60, need["until_minute"] * 60) for need in self.needs if need["needs"] == "gate"}
        wide = max((max(map(abs, span)) for span in alone.values()), default=0)
        for flight in self.between(run, since - wide, until + wide + 1):
            if not flight["turn"] and flight["kind"] in alone:
                begin, end = (flight["expected"] + round(value) for value in alone[flight["kind"]])
                if begin < until and end > since:
                    found.append({"gate": flight["gate"], "since": begin, "until": end,
                                  "arrival": flight if flight["kind"] == "arrival" else None,
                                  "departure": flight if flight["kind"] == "departure" else None})
        return sorted(found, key=lambda item: (item["gate"], item["since"]))

    @staticmethod
    def _row(row, prefix):
        return {name.removeprefix(prefix): row[name] for name in row.keys() if name.startswith(prefix)}

    def parked(self, run, at):
        """The gates with an aircraft at this time."""
        return sorted({item["gate"] for item in self.turns(run, at, at + 1)})

    def _standing(self, run, hits, since, until):
        """(from, until) while aircraft stand at the gates of these resources, or at gates where they are."""
        gates = {gate for gate, there in self.equipment.items() if there & hits}
        return [(item["since"], item["until"]) for item in self.turns(run, since, until) if item["gate"] in gates]

    def free(self, run, hits, since, until):
        """The periods without a flight that needs these resources, as far as a present plan reaches."""
        plan = self.plan(run)
        if not plan or plan["old"]:
            return []
        until, at, found = min(until, plan["until"]), since, []
        busy = [*((begin, end) for begin, end, _, _ in self.used(run, hits, since, until)), *self._standing(run, hits, since, until)]
        for begin, end in [*sorted(busy), (until, until)]:
            if begin > at:
                found.append((at, begin))
            at = max(at, end)
        return found

    def quiet(self, run, hits, length, now, within=DAY):
        """The next period without a flight that needs these resources.

        state: unknown (no present plan), unused (no flight ever needs them), found or none; the longest one is also given.
        """
        plan = self.plan(run)
        if not plan or plan["old"]:
            return {"state": "unknown"}
        until = min(now + within, plan["until"])
        used = sorted([*((begin, end) for begin, end, _, _ in self.used(run, hits, now, until)), *self._standing(run, hits, now, until)])
        if not used and not self.used(run, hits, plan["since"], plan["until"]):
            return {"state": "unused"}
        free, at = [], now
        for begin, end in [*used, (until, until)]:
            if begin > at:
                free.append((at, begin))
            at = max(at, end)
        found = next((item for item in free if item[1] - item[0] >= length), None)
        longest = max(free, key=lambda item: (item[1] - item[0], -item[0]), default=None)
        return {"state": "found" if found else "none", "period": found, "longest": longest}
