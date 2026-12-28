"""What other areas and the command line may use of the simulation."""
import json
import math
import time

from ..pkg import times
from ..pkg.errors import Refused, problem
from .equipment import Controller, Inside, Network
from .files import Files
from .flights import EVERY
from .learning import describe, learn
from .plant import Plant
from .scoring import score
from .store import Store

LONGER = 900  # seconds that a run may go on after its end, or after the last check of a cause, to finish an action


class Site:
    """The only way in which actions reach the simulated airport."""

    def __init__(self, simulation, plant, run, now):
        self.simulation, self.plant, self.run, self.now = simulation, plant, run, now
        # What the rehearsal cannot know: operations that go wrong in this scenario.
        self.wrong = {item["do"]: item["result"] for item in plant.scenario["operations"]}

    def covers(self, resource):
        """A line is covered when all its parts are."""
        return all(part in self.plant.senders for part in self.plant.lines.of(resource) or [resource])

    def rehearse(self, operations, since, until, points):
        """Readings (resource, metric, time, value) of a copy on which the operations are carried out now."""
        return self.plant.expect(operations, self.now, since, until, points)

    def carry_out(self, do, target, text):
        """Returns whether the operation was completed."""
        result = self.wrong.get(do.partition("=")[0], "done")
        if result == "done" and not self.plant.operate(do, target, self.now):
            result = "not_completed"
        number = self.simulation.store.db.execute(
            "INSERT INTO simulation_operation (run, at, do, target, result) VALUES (?, ?, ?, ?, ?)",
            (self.run, self.now, do, target, result)).lastrowid
        if result != "not_completed":
            self.simulation.signals.take(self.run, [{
                "kind": "change", "id": f"operation-{number}", "source": "actions", "resource": target,
                "at": times.text(self.now), "text": text}])
        return result != "not_completed"


class Simulation:
    def __init__(self, database, catalogue, graph, signals, incidents, actions, collection, create=False):
        self.files = Files(catalogue, graph, signals, incidents.availability.services)
        self.people = graph.people
        self.graph, self.signals, self.incidents, self.actions = graph, signals, incidents, actions
        self.collection = collection
        self.look = lambda now: None  # called before every step; it may wait, or raise an exception to stop the run
        self.progress = lambda day, days: None  # called when a simulated day of a longer run begins
        self.store = Store(database, create=create)

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.store.close()

    def scenarios(self):
        return self.files.scenarios()

    def scenario_groups(self):
        return [{"name": name, "scenarios": [dict(zip(("name", "title", "minutes"), item)) for item in items]}
                for name, items in self.files.groups()]

    def run(self, name, seed=1, real_time=False, *, person, limits="usual", actions=True, ask=False):
        """Runs a scenario until it ends or waits for people. Returns the number of the run and its state.

        limits: usual or fixed; actions: whether ACO may propose anything. Both are for comparisons.
        ask: whether the run also waits when a person has to confirm a cause.
        """
        self.people.need(person, "run", "run", name)
        scenario = self.files.scenario(name)
        plant = Plant(self.files, scenario, seed, self.graph.paths())
        tables = self._tables(name, plant)
        run = self.signals.start_run(plant.start)
        settings = {"limits": limits, "actions": actions, "mode": self.actions.mode()["mode"],
                    "learned": self.incidents.learned.in_use(), "analysis": self.incidents.present_settings()}
        self.store.db.execute("INSERT INTO simulation_run (run, scenario, seed, state, content, settings, recorded)"
                              " VALUES (?, ?, ?, 'running', ?, ?, ?)",
                              (run, name, seed, json.dumps(scenario, ensure_ascii=False), json.dumps(settings),
                               times.stamp(times.utc_now())))

        def begin():
            if scenario["flight_load"] is not None:
                periods = [(plant.start + round(item["from_minute"] * 60), item["load"]) for item in scenario["flight_load"]]
                ends = [*(since for since, _ in periods[1:]), None]
                self.signals.set_flight_load(run, [(since, until, load) for (since, load), until in zip(periods, ends)])
            plan = plant.plan
            if plan:
                self.signals.flights.set_plan(run, plan.since, plan.until, plan.flights, plan.since)
                self._update_flights(plant, plan, run, plant.start)
            self.incidents.begin(run, scenario["used_before"], limits == "fixed")
            if not actions:
                self.actions.stay_out(run)
            if ask:
                self.actions.ask_causes(run)
            settings = self.incidents.settings
            self.signals.take(run, [*plant.sources(plant.start), *(
                {"kind": "source", "source": f"equipment {number}", "at": times.text(plant.start), **source}
                for number, source in enumerate(self.collection.sources(tables), 1))])
            self.signals.take(run, plant.history(round(settings["history.days"]),
                                                 round(settings["history.minutes_around"] * 60)))
        return self._go(plant, run, plant.start, math.inf, real_time, begin)

    def _update_flights(self, plant, plan, run, now):
        """Passes on what is known by now. While the source of the flight data is old or silent, nothing new is."""
        source = self.files.flights["arrive_through"]
        age = plant.present(source, "data_age", now) if source in plant.senders else 0
        before = self.signals.flights.plan(run)["confirmed"]
        confirmed = before if age is None else max(before, now - round(age))
        self.signals.flights.update(run, confirmed, [change for change in plan.changes if before < change[0] <= confirmed])

    def _tables(self, name, plant):
        """The measuring points of the senders, when the scenario reads them like equipment."""
        if not plant.scenario["through_points"]:
            return []
        found = []
        for table in self.collection.tables():
            points = [point for point in table["points"] if point["resource"] in plant.senders]
            if points:
                found.append({**table, "points": points})
        have = {(point["resource"], point["metric"]) for table in found for point in table["points"]}
        controllers = {table["controller"] for table in found}
        for sender in plant.senders:
            if sender not in self.signals.known:
                raise Refused(problem("refused.no_resource_points", name=name, id=sender))
            if self.graph.types.resources[sender.split(":")[1]].get("only_counts"):
                continue  # these send by themselves
            if any((sender, name) not in have for name, metric in self.signals.known[sender].items()
                   if not metric.calculated and not (name == "answer_time" and sender in controllers)):
                raise Refused(problem("refused.no_points", name=name, id=sender))
        plant.collected = controllers | {resource for resource, _ in have}
        return found

    def _collection_point(self, plant, run, tables, clock):
        """Controllers and collection point of a run. They meet inside the program, at simulated time."""
        def way(table):
            controller = self._controller(plant, table, lambda: clock.now)
            if "answer_time" in self.signals.known[table["controller"]]:
                return Inside(controller, lambda: plant.present(table["controller"], "answer_time", clock.now))
            return Inside(controller, lambda: 1)

        def hand_over(to, events):
            return plant.connected(clock.now) and self.signals.take(to, events)

        point = self.collection.point(run, plant.start, tables, way, hand_over)
        point.waits = self.collection.buffer_file.exists()  # when the run goes on
        since = clock.now
        for clock.now in point.looks_before(since):  # a counter tells something only together with an earlier look at it
            point.look(clock.now)
        clock.now = since
        return point

    @staticmethod
    def _controller(plant, table, now):
        """The simulated other side of a table."""
        def total(resource, metric):
            at = now()
            counted, since = plant.total(resource, metric, at), plant.restarted(table, at)
            return counted if counted is None or since is None else counted - (plant.total(resource, metric, since) or 0)

        return Controller(table, lambda *point: plant.measured(*point, int(now())), total, lambda: plant.trouble(table, now()),
                          lambda *point: plant.quality(*point, now()))

    def equipment(self, name, person):
        """Starts the equipment of a scenario on the network of this computer. It goes on until it is closed."""
        self.people.need(person, "run", "equipment", name)
        plant = Plant(self.files, self.files.scenario(name), 1, self.graph.paths())
        tables = self._tables(name, plant)
        if not tables:
            raise Refused(problem("refused.no_points", name=name, id=plant.senders[0]))
        began = time.time()

        def now():
            return plant.start + time.time() - began

        try:
            return Network([(self._controller(plant, table, now), self.collection.address(table)) for table in tables],
                           self.collection.certificates)
        except OSError:
            raise Refused(problem("refused.port_used", address=", ".join(table["address"] for table in tables))) \
                from None

    def go_on(self, run=None, minutes=None, real_time=False, *, person):
        """Continues a waiting run, at most for some minutes of its time."""
        self.people.need(person, "run", "continue", run)
        if minutes is not None and minutes <= 0:
            raise Refused(problem("refused.bad_minutes"))
        rows = self.store.rows("SELECT * FROM simulation_run WHERE state = 'waiting' AND (?1 IS NULL OR run = ?1)"
                               " ORDER BY run DESC LIMIT 1", run)
        if not rows:
            raise Refused(problem("refused.no_waiting_run") if run is None else
                          problem("refused.run_not_waiting", run=str(run)))
        row = rows[0]
        plant = Plant(self.files, json.loads(row["content"]), row["seed"], self.graph.paths())
        for done in self.store.rows("SELECT * FROM simulation_operation WHERE run = ? ORDER BY number", row["run"]):
            if done["result"] == "done":
                plant.operate(done["do"], done["target"], done["at"])
        self._tables(row["scenario"], plant)
        now = self.signals.run(row["run"])["now"]
        # Only one program may continue a run.
        if not self.store.db.execute("UPDATE simulation_run SET state = 'running' WHERE run = ? AND state = 'waiting'",
                                     (row["run"],)).rowcount:
            raise Refused(problem("refused.run_not_waiting", run=str(row["run"])))
        return self._go(plant, row["run"], now + plant.step, math.inf if minutes is None else now + minutes * 60, real_time)

    def _go(self, plant, run, since, stop, real_time, begin=lambda: None):
        try:
            begin()
            now, waits = self._steps(plant, run, since, stop, real_time)
            if waits:
                self.incidents.save(run)
                self._set(run, state="waiting")
                return {"run": run, "state": "waiting", "at": times.text(now), "actions": self.actions.waiting(run),
                        "causes": self.actions.asked(run),
                        "checks": [item["work_order"] for item in self.actions.under_check(run) if item["told"]]}
            self.actions.finish(run, now, Site(self, plant, run, now))
            result = self._score(plant.scenario["expected"], run)
            self.signals.expire(run)
        except BaseException:
            self._set(run, state="stopped")
            self.signals.end(run)
            self.actions.finish(run, self.signals.run(run)["now"])
            raise
        self._set(run, state="finished", score=json.dumps(result))
        self.signals.end(run)
        return {"run": run, "state": "finished", "score": result}

    def _set(self, run, **values):
        names = ", ".join(f"{name} = ?" for name in values)
        self.store.db.execute(f"UPDATE simulation_run SET {names} WHERE run = ?", (*values.values(), run))

    def _steps(self, plant, run, since, stop, real_time):
        """Returns the time of the last step and whether people have to decide before the next one."""
        site, now, began, self.slowest = Site(self, plant, run, since), since, time.monotonic(), 0
        point = self._collection_point(plant, run, self._tables("", plant), site) if plant.collected else None
        plan = plant.plan
        days = math.ceil((plant.end - plant.start) / 86400)
        while True:
            self.look(now)
            if real_time:
                time.sleep(max(0, began + now - since - time.monotonic()))
            before = time.monotonic()
            self.signals.move_clock(run, now)
            site.now = now
            self.signals.take(run, plant.events(now))
            if plan and (now - plant.start) // EVERY > (now - plant.start - plant.step) // EVERY:
                self._update_flights(plant, plan, run, now)
            if point:
                point.step(now)
            if days > 1 and (now - plant.start) % 86400 == 0 and now < plant.end:
                self.progress((now - plant.start) // 86400 + 1, days)
            self.incidents.step(run, now)
            waits = self.actions.step(run, now, site)
            self.slowest = max(self.slowest, time.monotonic() - before)
            ended = now >= plant.end and (not self.actions.busy(run, now)
                                          or now >= max(plant.end, self.actions.last_check(run) or 0) + LONGER)
            if ended or waits or now >= stop:
                return now, not ended
            now += plant.step

    def judged(self, expected, run):
        """The incidents of a run without merged ones, and the one that scores judge: the one with the expected cause,
        or else with the expected priority, or else the first, or None."""
        found = [item for item in self.incidents.list(run) if item["state"] != "merged"]
        named = next((item for item in found if item["cause"] == expected.get("cause")),
                     next((item for item in found if item["priority"] == expected.get("priority")), found[0] if found else None))
        return found, named

    def _score(self, expected, run):
        found, named = self.judged(expected, run)
        return score(expected, found, self.incidents.show(named["number"]) if named else None,
                     sorted({item["area"] for item in self.incidents.crowding.list(run)}),
                     sorted({item["resource"] for item in self.incidents.supplies.list(run)}))

    def learn(self, runs=None, seed=1, workers=None, *, person):
        """Makes a new version of the learned method and compares it with the rule. Returns its number."""
        person, learned = self.people.need(person, "decide", "learn"), self.incidents.learned
        if runs is not None and runs < 1 or seed < 1:
            raise Refused(problem("refused.bad_learning"))
        kind, limits, metrics, models = learned.settings["type"], None, {}, set()
        for name, item in sorted(self.signals.resources.items()):
            if item["type"] == kind and item["fields"].get("model"):
                known = {metric: found for metric, found in self.signals.known[name].items() if found.wear}
                present = {metric: found.limit for metric, found in known.items()}
                if limits is None:
                    limits, metrics = present, known
                if present == limits:  # one version is only for models with the same limits
                    models.add(item["fields"]["model"])
        if not limits or None in limits.values():
            raise Refused(problem("refused.nothing_to_learn", type=kind))
        plan = describe(self.files, metrics, sorted(models), learned.settings)
        return learned.add(*learn(plan, learned.settings, seed, runs, workers), person, times.stamp(times.utc_now()))

    def causes(self):
        """The scenarios with a known answer about the cause, which can also be that it is unknown."""
        return [name for name in self.files.scenarios() if self.files.scenario(name)["expected"].get("cause")]

    def judge(self, scenario, resource, stated):
        """right, wrong or unknown for a first cause. not_allowed: whether it states what the scenario does not allow.

        resource: the cause, or None for unknown; stated: (resource, kind or state) of every conclusion."""
        expected = self.files.scenario(scenario)["expected"]
        result = "right" if (resource or "unknown") == expected["cause"] else "unknown" if resource is None else "wrong"
        refused = {(item["resource"], item[field]) for item in expected.get("not_allowed", []) for field in ("kind", "state")
                   if field in item}
        return {"result": result, "not_allowed": bool(refused & set(stated))}

    def runs(self):
        return [{"run": row["run"], "scenario": row["scenario"], "seed": row["seed"], "state": row["state"],
                 "started": times.text(self.signals.run(row["run"])["started"]),
                 "right": json.loads(row["score"])["right"] if row["score"] else None,
                 "checks": json.loads(row["score"])["checks"] if row["score"] else None,
                 **{name: json.loads(row["settings"])[name] if row["settings"] else default
                    for name, default in (("limits", "usual"), ("actions", True))}}
                for row in self.store.rows("SELECT * FROM simulation_run ORDER BY run")]

    def facts(self):
        """Run -> everything that comparisons need, with the cause that the scenario names. Both can be None in older runs."""
        found = {}
        for row in self.store.rows("SELECT * FROM simulation_run"):
            content, settings = json.loads(row["content"] or "null"), json.loads(row["settings"] or "null")
            found[row["run"]] = {
                **{name: row[name] for name in ("run", "scenario", "seed", "state", "recorded")}, "content": content,
                "settings": settings, "cause": content and content["expected"].get("cause"), "end": self.signals.run(row["run"])["now"],
                "right": json.loads(row["score"])["right"] if row["score"] else None,
                "special": settings is not None and (settings["limits"] == "fixed" or not settings["actions"])}
        return found

    def fault_start(self, run, first, resources):
        """When the simulated fault began that belongs to an incident, or None.

        first: the first abnormal reading, in seconds; resources: those that the incident is about.
        """
        rows = self.store.rows("SELECT content FROM simulation_run WHERE run = ?", run)
        if not rows or rows[0]["content"] is None:
            return None
        started = self.signals.run(run)["started"]
        found = []
        for fault in json.loads(rows[0]["content"])["faults"]:
            since = started + fault["at_minute"] * 60
            until = since + fault["minutes"] * 60 if fault["minutes"] else math.inf
            if fault["target"] in resources and since <= first < until:
                found.append(round(since))
        return max(found, default=None)
