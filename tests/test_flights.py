"""The flight plan, the load that follows from it, affected flights and quiet times."""
import json
import random
from collections import Counter
from unittest import mock

from aco.incidents.flights import affected
from aco.pkg import times
from aco.simulation.flights import Plan

from .support import DAY, HOUR, NOW, Airport, slow

E01, E02, BELT1 = "apt:gate:e01", "apt:gate:e02", "mec:baggage-belt:01"
BRIDGE, SORTING = "mec:boarding-bridge:e01", "apt:service:baggage-sorting"
MORNING = NOW + 8 * HOUR


def flight(number, kind, planned, gate=E01, belt=None, passengers=100):
    return {"number": number, "kind": kind, "planned": planned, "gate": gate, "belt": belt, "passengers": passengers}


def alert(resource, kind="out_of_range", started=MORNING, ended=None):
    return {"resource": resource, "kind": kind, "started": started, "ended": ended}


class OwnPlan(Airport):
    """A run with a few flights that the test writes itself."""

    def setUp(self):
        super().setUp()
        self.open()
        self.number = self.signals.start_run(MORNING)
        self.flights = self.signals.flights

    def plan(self, *flights, confirmed=MORNING):
        self.flights.set_plan(self.number, NOW, NOW + 2 * DAY, flights, confirmed)

    def affected(self, *alerts, unavailable=None, closed=None, now=MORNING):
        return affected(self.signals, self.incidents.paths, self.number, alerts, unavailable or {}, closed, now)

    def numbers(self, *alerts, **options):
        return {item["number"]: item["effect"] for item in self.affected(*alerts, **options)["flights"]}

    def test_delay_of_40_minutes(self):
        self.plan(flight("A1", "departure", MORNING + HOUR), *(
            flight(f"B{minute}", "arrival", MORNING + minute * 60) for minute in range(3)))
        self.assertEqual(self.signals.flight_load(self.number, MORNING), "low")
        later = MORNING + HOUR + 2400
        self.flights.update(self.number, MORNING, [(MORNING - 600, "A1", "expected", later)])
        shown = self.flights.one(self.number, "A1")
        self.assertEqual((shown["state"], shown["planned"], shown["expected"]),
                         ("delayed", times.text(MORNING + HOUR), times.text(later)))
        self.assertEqual(shown["changes"], [{"at": times.text(MORNING - 600), "field": "expected",
                                             "before": times.text(MORNING + HOUR), "after": times.text(later)}])
        self.assertEqual(self.flights.between(self.number, MORNING + HOUR, MORNING + HOUR + 60), [])
        for command, text in ((("flights", "A1"), "time changed from"), (("flights", "--gate", E01), "A1, departure")):
            self.assertIn(text, self.run_aco(*command)[1])
        self.assertIn("No flights", self.run_aco("flights", "--gate", E02)[1])
        self.assertEqual(self.run_aco("flights", "none")[0], 1)

    def test_parked_while_a_flight_needs_the_gate(self):
        self.plan(flight("D1", "departure", MORNING + 1800), flight("A1", "arrival", MORNING - 1200, gate=E02),
                  flight("A2", "arrival", MORNING - 2400, gate="apt:gate:e03"), flight("D2", "departure", MORNING + 3600, gate="apt:gate:e04"))
        self.assertEqual(self.flights.parked(self.number, MORNING), [E01, E02])

    def test_load_follows_the_limits(self):
        def many(count, hour):
            return [flight(f"F{hour}-{place}", "arrival", NOW + hour * HOUR + place * 60) for place in range(count)]
        self.plan(*many(4, 8), *many(5, 9), *many(11, 10), *many(12, 11))
        self.assertEqual([self.signals.flight_load(self.number, NOW + hour * HOUR + 1800) for hour in range(8, 12)],
                         ["low", "normal", "normal", "peak"])
        self.assertEqual(self.signals.later_loads(self.number, MORNING),
                         [(NOW + 9 * HOUR, "normal"), (NOW + 11 * HOUR, "peak"), (NOW + 12 * HOUR, "low")])
        self.assertEqual(self.signals.flight_load(self.number, NOW + 3 * DAY), "unknown")

    def test_old_data(self):
        self.plan(flight("A1", "departure", MORNING + HOUR), confirmed=MORNING - 901)
        self.assertEqual(self.signals.flight_load(self.number, MORNING), "unknown")
        self.assertEqual(self.signals.later_loads(self.number, MORNING), [])
        self.assertEqual(self.signals.quiet(self.number, BELT1, 60), {"state": "unknown"})
        found = self.affected(alert(BRIDGE))
        self.assertEqual((found["state"], len(found["flights"])), ("old", 1))
        self.assertIn("the flight data is old", self.run_aco("flights")[1])

    def test_a_bridge_affects_only_its_gate(self):
        self.plan(flight("A1", "departure", MORNING + HOUR, passengers=120), flight("A2", "arrival", MORNING + 2 * HOUR, belt=BELT1),
                  flight("B1", "departure", MORNING + HOUR, gate=E02), flight("A3", "departure", MORNING + 5 * HOUR))
        self.assertEqual(self.numbers(alert(BRIDGE)), {"A1": "affected", "A2": "affected"})
        self.assertEqual(self.affected(alert(BRIDGE))["passengers"], 220)
        self.assertEqual(self.numbers(alert(BRIDGE, "declining")), {"A1": "at_risk", "A2": "at_risk"})

    def test_a_belt_affects_only_its_flights(self):
        self.plan(flight("A1", "arrival", MORNING, belt=BELT1), flight("A2", "arrival", MORNING, belt="mec:baggage-belt:02"))
        self.assertEqual(self.numbers(alert(BELT1)), {"A1": "affected"})
        # The whole circuit feeds all belts.
        self.assertEqual(self.numbers(alert("mec:circuit:reclaim")), {"A1": "at_risk", "A2": "at_risk"})

    def test_a_whole_service(self):
        self.plan(flight("A1", "departure", MORNING + HOUR), flight("A2", "departure", MORNING + 10 * 60),
                  flight("A3", "arrival", MORNING + HOUR, belt=BELT1), flight("A4", "departure", MORNING - 1200))
        self.assertEqual(self.numbers(alert("mec:sorter:st-1")), {"A1": "at_risk"})
        failed = {SORTING: [(MORNING - 2 * HOUR, None)]}
        self.assertEqual(self.numbers(unavailable=failed), {"A1": "affected", "A2": "affected", "A4": "affected"})
        self.assertEqual(self.affected(alert("mec:chiller:ch-1"))["flights"], [])

    def test_a_closed_incident_keeps_its_list(self):
        self.plan(flight("A1", "departure", MORNING + 600), flight("A2", "departure", MORNING + 5 * HOUR))
        ended, closed = alert(BRIDGE, ended=MORNING + HOUR), MORNING + HOUR
        self.assertEqual(self.numbers(ended, closed=closed, now=closed), {"A1": "affected"})
        self.assertEqual(self.numbers(ended, closed=closed, now=closed + 4 * HOUR), {"A1": "affected"})

    def test_quiet_times(self):
        # The belt is needed from 10 to 45 minutes after each arrival.
        self.plan(flight("A1", "arrival", MORNING, belt=BELT1), flight("A2", "arrival", MORNING + 2 * HOUR, belt=BELT1),
                  flight("A3", "departure", MORNING + 600))
        self.assertEqual(self.signals.quiet(self.number, BELT1, 80)["period"], (MORNING + 2700, MORNING + 2 * HOUR + 600))
        self.assertEqual(self.signals.quiet(self.number, BELT1, 90)["period"], (MORNING + 2 * HOUR + 2700, MORNING + DAY))
        self.assertEqual(self.signals.quiet(self.number, "mec:chiller:ch-1", 60), {"state": "unused"})
        for values in ((BELT1, 0), (BELT1, 1441), ("mec:none:1", 60)):
            self.problems(self.signals.quiet, self.number, *values)
        self.assertIn("no flight needs it from", self.run_aco("quiet", BELT1, "--minutes", "80")[1])
        self.assertEqual(self.actions._quiet(self.number, MORNING, BELT1, 80),
                         {"at": MORNING + 2700, "until": MORNING + 2 * HOUR + 600})

    def test_free_times(self):
        self.plan(flight("A1", "arrival", MORNING, belt=BELT1), flight("A2", "arrival", MORNING + 2 * HOUR, belt=BELT1))
        found = self.signals.free_times(self.number, BELT1, HOUR, MORNING + 5 * HOUR)
        self.assertEqual(found, [(MORNING + 2700, MORNING + 2 * HOUR + 600, True),
                                 (MORNING + 2 * HOUR + 2700, MORNING + 5 * HOUR, True)])
        self.assertEqual(self.signals.free_times(self.number, BELT1, 2 * HOUR, MORNING + HOUR), [])
        # Always needed: times of low load. The end of the last known load is unknown.
        loads = [(MORNING + HOUR, "peak"), (MORNING + 3 * HOUR, "low"), (MORNING + 5 * HOUR, "normal"), (MORNING + 9 * HOUR, "low")]
        with mock.patch.object(self.flights, "free", lambda *_: []), \
                mock.patch.object(self.signals, "later_loads", lambda *_: loads):
            found = self.signals.free_times(self.number, BELT1, 2 * HOUR, MORNING + DAY)
        self.assertEqual(found, [(MORNING + 3 * HOUR, MORNING + 5 * HOUR, False), (MORNING + 9 * HOUR, MORNING + 11 * HOUR, False)])

    def test_no_quiet_time(self):
        self.plan(*(flight(f"A{place}", "arrival", MORNING - HOUR + place * 2400, belt=BELT1) for place in range(42)))
        found = self.signals.quiet(self.number, BELT1, 60)
        self.assertEqual((found["state"], found["period"], found["longest"][1] - found["longest"][0]), ("none", None, 300))
        self.assertIn("Longest", self.run_aco("quiet", BELT1)[1])
        # Two arrivals in each hour: the load is low, so that is the next best answer.
        self.assertEqual(self.actions._quiet(self.number, MORNING, BELT1, 60), {"at": MORNING})


class Simulated(Airport):
    @slow
    def test_load_is_the_one_of_the_scenario(self):
        """In every scenario, hour by hour; nothing moves in the closed hours. Delays may move a flight beyond a limit in a few hours."""
        self.open()
        hours = moved = 0
        files = self.simulation.files
        offset = round(self.signals.flights.zone.utcoffset(None).total_seconds())
        closed = files.flights["closed"]

        def stated_at(hour, periods, start):
            if closed["from_hour"] <= (hour + offset) % 86400 // HOUR < closed["until_hour"]:
                return "low"
            return [load for minute, load in periods if start + minute * 60 <= hour][-1]
        for name in self.simulation.scenarios():
            scenario = files.scenario(name)
            start = int(times.parse(scenario["start"]).timestamp())
            periods = [(item["from_minute"], item["load"]) for item in scenario["flights"]]
            run = self.signals.start_run(start)
            for seed in (1, 2, 3):
                plan = Plan(files.flights, periods, start, start + scenario["minutes"] * 60, self.signals.resources,
                            lambda at, kind, seed=seed: random.Random(f"{seed}:{kind}:{at}"), offset=offset)
                self.signals.store.db.execute("DELETE FROM signals_flight_plan")
                self.signals.store.db.execute("DELETE FROM signals_flight")
                self.signals.flights.set_plan(run, plan.since, plan.until, plan.flights, start)
                stated = [(hour, stated_at(hour, periods, start)) for hour in range(start, start + round(scenario["minutes"]) * 60, HOUR)]
                self.assertEqual(self.signals.flights.loads(run, start, stated[-1][0] + 1), stated, (name, seed))
                self.signals.flights.update(run, start, plan.changes)
                hours += len(stated)
                moved += len(set(stated) - set(self.signals.flights.loads(run, start, stated[-1][0] + 1)))
        self.assertLess(moved / hours, 0.01)

    def test_plan_is_repeatable(self):
        self.open()
        for seed in (1, 1, 2):
            self.simulation.run("quiet-night", seed=seed)
        one, again, other = ([tuple(row)[1:] for row in self.signals.store.rows(
            "SELECT * FROM signals_flight WHERE run = ? ORDER BY number", run)] for run in (1, 2, 3))
        self.assertEqual(one, again)
        self.assertNotEqual(one, other)
        self.assertGreaterEqual(len(one), 40)  # a low load at night, and nothing in the closed hours
        self.assertEqual({count for count in Counter(row[0] for row in one).values()}, {1})

    def test_plan_goes_on_after_a_stop(self):
        """Delays arrive once, whether the run stops or not."""
        self.change_file("flights", lambda content: content["simulated"].update(delayed_share=1))
        self.open()
        self.act()
        self.simulation.run("configuration-fault")
        before = len(self.signals.store.rows("SELECT * FROM signals_flight_change WHERE run = 1"))
        self.again()
        self.actions.approve(1, "Zhao")
        self.simulation.go_on()
        self.actions.set_mode("advice", "Li")
        self.simulation.run("configuration-fault")
        one, other = ([tuple(row)[1:] for row in self.signals.store.rows(
            "SELECT * FROM signals_flight_change WHERE run = ? ORDER BY at, number", run)] for run in (1, 2))
        self.assertGreater(len(one), before)
        self.assertLessEqual(set(other), set(one))  # the first run goes on longer to check its action
        self.assertEqual(len(one), len(set(one)))

    def test_stalled_feed_stops_the_flight_data(self):
        self.open()
        self.simulation.run("stalled-feed")
        plan, run = self.signals.flights.plan(1), self.signals.run(1)
        self.assertLess(abs(plan["confirmed"] - (run["started"] + 600)), 60)
        self.assertIn("flight load: unknown", self.run_aco("flights")[1])

    def test_business_view(self):
        self.open()
        self.simulation.run("configuration-fault")
        for language, words in (("en", ("Affected flights: ", "passengers (estimated): ", "and ", " more")),
                                ("zh-CN", ("受影响的航班：", "旅客（估计）：", "另有"))):
            code, output, _ = self.run_aco("incident", "1", "--view", "business", "--lang", language)
            self.assertEqual(code, 0)
            for word in words:
                self.assertIn(word, output)
        shown = json.loads(self.run_aco("incident", "1", "--json")[1])["flights"]
        self.assertEqual(shown["passengers"], sum(item["passengers"] for item in shown["flights"]))

    def test_wrong_files(self):
        def wrong(edit):
            self.change_file("flights", edit)
            found = self.problems(self.open)
            self.change_file("flights", lambda content: (content.clear(), content.update(kept)))
            return found[0][1]["item"]

        kept = json.loads((self.catalogue / "flights.json").read_text(encoding="utf-8"))
        self.assertEqual(wrong(lambda content: content["load"].update(peak_from=0)), "load.peak_from")
        self.assertEqual(wrong(lambda content: content["needs"][0].update(needs="apt:service:none")), "needs 1")
        self.assertEqual(wrong(lambda content: content["needs"][1].update(until_minute=-5)), "needs 2")
        self.assertEqual(wrong(lambda content: content["simulated"].update(delayed_share=2)), "simulated")
        self.open()
        for value in ([], [{"from_minute": 0, "load": "high"}], {"each_day": []}):
            name = self.scenario(flights=value)
            self.assertEqual(self.problems(self.simulation.files.scenario, name)[0][1]["item"], "flights")
