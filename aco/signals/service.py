"""What other areas and the command line may use of the signals."""
import json

from ..pkg import times
from ..pkg.errors import Refused, problem
from . import queries
from .cooling import Cooling
from .flights import DAY, Flights
from .intake import Counts, Intake
from .metrics import Metrics
from .passengers import Passengers
from .passengers import inside as people_inside  # noqa: F401 the simulation uses the same times
from .store import Store

SILENT_BY_PLAN = ("planned", "retired")
STEP = 300
LATE = 3  # intervals between the time of a reading and its arrival


class Signals:
    def __init__(self, database, catalogue, graph, create=False):
        self.metrics, self.paths = Metrics(catalogue, graph), graph.paths()
        self.people = graph.people
        self.resources = {item["id"]: item for item in graph.find()}
        self.known = {identifier: self.metrics.of(item) for identifier, item in self.resources.items()}
        self.store = Store(database, create=create)
        counters = {identifier for identifier, item in self.resources.items()
                    if graph.types.resources[item["type"]].get("only_counts")}
        self.intake = Intake(self.store, self.metrics, self.known, Counts(self.resources, self.known, counters))
        self._expected, self._points = {}, {}
        try:
            def now(run):
                return self.run(run)["now"]

            self.flights = Flights(self.store, catalogue, self.resources, graph.zone, now)
            self.passengers = Passengers(self.store, catalogue, self.resources, counters, self.flights, self.readings,
                                         self.expected, now)
            self.cooling = Cooling(catalogue, self.resources, self.passengers, self.readings, self.expected, now,
                                   self.paths)
        except Refused:
            self.store.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.store.close()

    # --- runs and their clocks

    def start_run(self, now):
        with self.store.change():
            return self.store.db.execute("INSERT INTO signals_run (started, now) VALUES (?, ?)", (now, now)).lastrowid

    def move_clock(self, run, now):
        self.store.db.execute("UPDATE signals_run SET now = ? WHERE number = ?", (now, run))

    def end(self, run):
        """The run gets no more readings."""
        self.store.db.execute("UPDATE signals_run SET ended = now WHERE number = ? AND ended IS NULL", (run,))

    def run(self, number=None):
        """The run with this number, or the latest."""
        found = self.store.rows("SELECT * FROM signals_run WHERE ?1 IS NULL OR number = ?1 ORDER BY number DESC LIMIT 1",
                                number)
        if not found:
            raise Refused(problem("refused.no_runs") if number is None else problem("refused.unknown_run", run=str(number)))
        return dict(found[0])

    # --- data

    def take(self, run, events):
        """Takes in events that arrive now, by the clock of the run."""
        self._expected.pop(run, None)
        self._points.pop(run, None)
        events, now = list(events), self.run(run)["now"]
        count = self.intake.take(run, events, now)
        calculated = self.cooling.corrected(run, events)
        if calculated:
            self.intake.add_calculated(run, [(chiller, "energy_per_cooling", at, value) for chiller, at, value in calculated], now)
        return count

    def receive(self, run, events, person):
        """Events that a person hands in."""
        self.people.need(person, "data", "receive", run)
        return self.take(run, events)

    def points(self, run):
        """Collection point -> the resources whose readings arrive through it."""
        if run not in self._points:
            self._points[run] = {
                row["point"]: [item for item in json.loads(row["resources"] or "[]") if item in self.expected(run)]
                for row in self.store.rows("SELECT * FROM signals_source WHERE run = ? AND point IS NOT NULL", run)
                if "metric" in json.loads(row["covers"])}
        return self._points[run]

    # --- flights

    def set_flight_load(self, run, periods):
        """periods: (since, until or None, low, normal or peak), one after the other."""
        with self.store.change():
            self.store.db.executemany("INSERT INTO signals_flight_load VALUES (?, ?, ?, ?)",
                                      [(run, *period) for period in periods])

    def flight_load(self, run, at):
        """low, normal, peak or unknown: as stated for the run, or from its flight plan."""
        found = self.store.rows("SELECT load FROM signals_flight_load WHERE run = ? AND since <= ?"
                                " AND (until IS NULL OR until > ?)", run, at, at)
        return found[0]["load"] if found else self.flights.load(run, at)

    def peak_since(self, run, at):
        """When the flight peak began that lasts at this time, or None."""
        if self.flight_load(run, at) != "peak":
            return None
        since = at // STEP * STEP
        while since > at - DAY and self.flight_load(run, since - STEP) == "peak":
            since -= STEP
        return since

    def later_loads(self, run, at):
        """(time, flight load) of every known period that begins later."""
        return [(row["since"], row["load"]) for row in self.store.rows(
            "SELECT since, load FROM signals_flight_load WHERE run = ? AND since > ? ORDER BY since", run, at)] \
            or self.flights.later_loads(run, at)

    def quiet(self, run, resource, minutes):
        """The next time, within 24 hours, at which no flight needs this resource or what depends on it."""
        if resource not in self.known:
            raise Refused(problem("refused.unknown_resource", id=resource))
        if minutes <= 0 or minutes * 60 > DAY:
            raise Refused(problem("refused.bad_quiet_minutes"))
        return self.flights.quiet(run, {resource, *self.paths.affected(resource)}, round(minutes * 60),
                                  self.run(run)["now"])

    def free_times(self, run, resource, seconds, until):
        """(from, until, whether no flight needs it) of every known time of this length before until: without a flight that
        needs the resource, or, if there is none, with low flight load. The last load has no known end."""
        now = self.run(run)["now"]
        free = [(*period, True) for period in self.flights.free(run, {resource, *self.paths.affected(resource)}, now, until)]
        loads = [(now, self.flight_load(run, now)), *self.later_loads(run, now)]
        ends = [*(since for since, _ in loads[1:]), loads[-1][0] + seconds]
        low = [(since, min(until, end), False) for (since, load), end in zip(loads, ends)
               if load == "low"]
        return next((long for long in ([item for item in found if item[1] - item[0] >= seconds] for found in (free, low))
                     if long), [])

    def expected(self, run):
        """Resources whose readings are expected: resource -> metric -> definition."""
        if run not in self._expected:
            found = {}
            for row in self.store.rows("SELECT * FROM signals_source WHERE run = ?", run):
                if "metric" in json.loads(row["covers"]):
                    for identifier in json.loads(row["resources"] or "null") or self.known:
                        if self.known[identifier] and self.resources[identifier]["status"] not in SILENT_BY_PLAN:
                            found[identifier] = self.known[identifier]
            self._expected[run] = dict(sorted(found.items()))
        return self._expected[run]

    def readings(self, run, resource, metric, since, until, arrived=None):
        point = self.intake.points.get((resource, metric))
        return queries.readings(self.store, run, point, resource, metric, since, until, arrived) if point else []

    def events(self, run, kind, resource, since, until, arrived=None):
        return queries.events(self.store, run, kind, resource, since, until, arrived)

    def keep(self, run, events=(), readings=()):
        """Keeps evidence beyond its period. readings: (resource, metric, since, until), also those that never came."""
        rows = [(run, number, None, None, None) for number in events]
        rows += [(run, None, self.intake.points[resource, metric], since, until)
                 for resource, metric, since, until in readings if (resource, metric) in self.intake.points]
        with self.store.change():
            for row in rows:  # NULL is never equal in UNIQUE, so repeats are found here
                self.store.db.execute(
                    "INSERT INTO signals_kept SELECT ?1, ?2, ?3, ?4, ?5 WHERE NOT EXISTS (SELECT 1 FROM signals_kept"
                    " WHERE run = ?1 AND event IS ?2 AND point IS ?3 AND since IS ?4 AND until IS ?5)", row)

    def expire(self, run):
        days = {name.split(".")[1]: value for name, value in self.metrics.settings.items() if "." in name}
        return queries.expire(self.store, run, self.run(run)["now"], days)

    def remove_old(self, run, person):
        self.people.need(person, "manage", "expire", run)
        return self.expire(run)

    def quarantine(self, run):
        return [{"at": times.text(row["arrived"]), "source": row["source"], "reason": row["reason"],
                 "values": json.loads(row["reason_values"]), "content": json.loads(row["content"])}
                for row in queries.quarantine(self.store, run)]

    @staticmethod
    def _gaps(readings, interval, since, until):
        """Times without any reading, longer than a missing one or two."""
        moments = [since - interval, *(item.at for item in readings if since <= item.at <= until), until + interval]
        return [{"since": times.text(one + interval), "until": times.text(other - interval)}
                for one, other in zip(moments, moments[1:]) if other - one > LATE * interval]

    def evidence(self, run, resource, since, until):
        """All kinds of data for one resource in one window, for people and programs."""
        if resource not in self.known:
            raise Refused(problem("refused.unknown_resource", id=resource))
        metrics, run_now = [], self.run(run)
        for name, metric in self.known[resource].items():
            found = [item for item in self.readings(run, resource, name, since, until, arrived=2**62)]
            if found:
                values = [item.value for item in found]
                metrics.append({"metric": name, "unit": metric.unit, "count": len(found), "lowest": min(values),
                                "highest": max(values), "latest": values[-1], "at": times.text(found[-1].at),
                                # Values from before the run are its given history.
                                "late": sum(item.at >= run_now["started"] and item.arrived - item.at > LATE * metric.interval
                                            for item in found),
                                "bad": sum(item.quality == 2 for item in found),
                                "gaps": self._gaps(found, metric.interval, max(since, run_now["started"]),
                                                   min(until, run_now["now"]))})
        result = {"resource": resource, "since": times.text(since), "until": times.text(until), "metrics": metrics}
        for kind in ("log", "trace", "change", "alert"):
            answer = self.events(run, kind, resource, since, until, arrived=2**62)
            result[kind] = {"state": answer.state, "sources": answer.sources, "items": [
                {"number": item.number, "at": times.text(item.at), "source": item.source, **item.content}
                for item in answer.items]}
        return result
