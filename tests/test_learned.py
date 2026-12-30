"""Learned detection of wear, and the advice when to repair."""
import datetime
import itertools
import json
import random
import statistics
import unittest
from unittest import mock

from aco.incidents import advice, learned, wear
from aco.incidents.learned import STEPS, better, seen
from aco.pkg import times
from aco.simulation import learning
from aco.simulation.service import Simulation

from .support import BELT, DAY, HOUR, NOW, Airport, BeltReadings, slow
from .test_wear import hours_of_wear

MADE = times.text(NOW)
METRICS = ["belt_tension", "motor_current", "temperature", "vibration"]
GOOD = {"learned": {"false": 0, "missed": 0, "days": 1.0}, "rule": {"false": 1, "missed": 1, "days": 2.0},
        "runs": 10, "worn": 5}


def table(warns):
    """A table over all states. warns(worst, second, growth, rising): whether it warns."""
    edges = [range(len(STEPS[name]) + 1) for name in ("worst", "second", "growth")] + [range(learned.BLOCKS)]
    return {",".join(map(str, state)): {"wait": 0, "warn": 1 if warns(*state) else -1, "seen": 99}
            for state in itertools.product(*edges)}


class Jump(unittest.TestCase):
    """The rule must not take a single jump for slow wear."""
    LEAST = 0.2

    def reported(self, growth, seed, noise=0.01):
        hours = hours_of_wear(seed, growth, noise)
        return next((hour / 24 - 7 for hour in range(7 * 24 + 1, 14 * 24 + 1)
                     if wear.declines(hours, hour * HOUR, self.LEAST)), None)

    def test_a_jump(self):
        hours = {hour * HOUR: 0.3 if hour > 60 else 0 for hour in range(1, 97)}
        self.assertTrue(wear.jumped(hours, 96 * HOUR))
        # Medians of single days can look like a slow rise: 2 of 4 days lie partly before and after the jump.
        found = [0.3, 0.2, 0.1, 0]
        with mock.patch.object(wear, "days", lambda *_: found), mock.patch.object(wear, "recent", lambda *_: 0.3):
            with mock.patch.object(wear, "jumped", lambda *_: False):
                self.assertTrue(wear.declines(hours, 96 * HOUR, self.LEAST))
            self.assertFalse(wear.declines(hours, 96 * HOUR, self.LEAST))
        slow = {hour * HOUR: 0.3 * hour / 96 for hour in range(1, 97)}
        self.assertFalse(wear.jumped(slow, 96 * HOUR))
        self.assertTrue(wear.declines(slow, 96 * HOUR, self.LEAST))

    def test_wear_is_found_as_early_as_before(self):
        for growth in (lambda day: 0.7 * day / 7, lambda day: 0.7 * (day / 7) ** 2):
            now = [self.reported(growth, seed) for seed in range(20)]
            with mock.patch.object(wear, "jumped", lambda *_: False):
                before = [self.reported(growth, seed) for seed in range(20)]
            self.assertEqual(now, before)
            self.assertNotIn(None, now)


class Table(unittest.TestCase):
    def test_what_it_sees(self):
        self.assertEqual(seen([[0, 0, 0, 0, 0]]), "0,0,0,0")
        # Worst 1.0 after 4 steps; second 0.4 after 2; growth 1.1 - 0.5 = 0.6 after 3; rising in all 4 half days.
        self.assertEqual(seen([[0.4, 0.5, 0.4, 0.4, 0.4], [1.1, 1.0, 0.5, 0.3, 0.1]]), "4,2,3,4")
        self.assertIsNone(seen([[0, 0, None, 0, 0]]))

    def test_reasons_against_a_version(self):
        def reasons(**changes):
            return better({**GOOD, "learned": {**GOOD["learned"], **changes}})
        self.assertEqual(reasons(), [])
        self.assertEqual(reasons(false=1, missed=1), [])  # as many as the rule
        self.assertEqual((reasons(missed=2), reasons(false=2)), (["missed"], ["false"]))
        self.assertEqual((reasons(days=2.0), reasons(days=None)), (["later"], ["later"]))

    def test_two_warnings_in_a_row(self):
        values = table(lambda worst, *_: worst > 3)
        run = {"states": [(60, "4,0,0,0"), (66, "1,0,0,0"), (72, "5,0,0,0"), (78, "5,0,0,0")]}
        self.assertEqual(learning.warned(run, values), 78)
        self.assertIsNone(learning.warned({"states": run["states"][:3]}, values))

    def test_comparison(self):
        values = table(lambda worst, *_: worst > 3)
        warn, calm = [(72, "5,0,0,0"), (78, "5,0,0,0")], [(72, "0,0,0,0"), (78, "0,0,0,0")]
        runs = [{"began": None, "limit": None, "states": warn, "rule": None},
                {"began": 80, "limit": None, "states": warn, "rule": 104},  # too early is false, too
                {"began": 30, "limit": 100, "states": warn, "rule": 102},
                {"began": 30, "limit": 100, "states": calm, "rule": None}]
        self.assertEqual(learning.compare(runs, values), {
            "learned": {"false": 2, "missed": 1, "days": 2.0}, "rule": {"false": 0, "missed": 1, "days": 2.0},
            "runs": 4, "worn": 3})


class Learning(Airport):
    def setUp(self):
        super().setUp()
        self.open()

    def learn(self, runs=60, seed=1):
        return self.simulation.learn(runs, seed, 1, person="Li")

    def plan(self):
        with mock.patch("aco.simulation.service.learn", lambda plan, *_: ({"plan": plan}, GOOD)):
            number = self.simulation.learn(1, 1, 1, person="Li")
        return json.loads(self.incidents.store.rows("SELECT content FROM incidents_learned WHERE number = ?", number)[0][0])["plan"]

    @slow
    def test_learning_runs_are_like_the_simulation(self):
        """Normal values and hourly scatter against a full run."""
        self.quick([BELT, "mec:controller:baggage-1"])
        plan, number = self.plan(), self.simulation.run("conveyor-more-load")["run"]
        now = self.signals.run(number)["now"]
        for name, metric in plan["metrics"].items():
            known = self.signals.known[BELT][name]
            normal = self.incidents.normals.normal(number, BELT, name, known, now)
            hours = wear.excess(wear.Series(self.incidents.normals._reader(number, BELT, now), known, name, now - 3 * DAY, now), normal)
            room = metric["sign"] * (known.limit - wear.expected(normal, normal["load"]))
            self.assertAlmostEqual(metric["room"] / room, 1, delta=0.25, msg=name)
            by_day = [[value for hour, value in hours.items() if hour // DAY == day] for day in {hour // DAY for hour in hours}]
            scatter = statistics.median(statistics.pstdev(values) for values in by_day if len(values) > 12)
            self.assertTrue(0.5 < metric["hourly"] / scatter < 2, (name, metric["hourly"], scatter))
            self.assertAlmostEqual(metric["least"] / wear.clear(known, normal), 1, delta=0.35, msg=name)

    @slow
    def test_same_seed_same_version(self):
        for number, seed in ((1, 1), (2, 1), (3, 2)):
            self.assertEqual(self.learn(seed=seed), number)
        first, second, third = (self.incidents.learned.version(number) for number in (1, 2, 3))
        self.assertEqual((first["content"], first["comparison"]), (second["content"], second["comparison"]))
        self.assertNotEqual(first["content"]["table"], third["content"]["table"])
        self.assertEqual((first["content"]["runs"], first["content"]["metrics"]), (60 * 8, METRICS))
        self.assertEqual(first["comparison"]["runs"], 30 * 8)
        self.assertTrue(all(state["seen"] >= 20 for state in first["content"]["table"].values()))

    def test_only_admins(self):
        number = self.incidents.learned.add({"table": {}, "runs": 1, "seed": 1, "models": [], "metrics": []}, GOOD, "Li", MADE)
        for person in ("Zhao", "Chen"):
            self.assertEqual(self.problems(self.simulation.learn, 1, person=person)[0][0], "refused.role")
            self.assertEqual(self.problems(self.incidents.use_version, number, person)[0][0], "refused.role")
            self.assertEqual(self.problems(self.incidents.use_version, None, person)[0][0], "refused.role")
        self.assertEqual(self.problems(self.incidents.use_version, None, "Li")[0][0], "refused.no_version_in_use")
        self.assertEqual(self.problems(self.incidents.use_version, 9, "Li")[0][0], "refused.unknown_version")
        self.assertEqual(self.problems(self.simulation.learn, 0, person="Li")[0][0], "refused.bad_learning")
        self.assertIsNone(self.incidents.learned.in_use())
        self.incidents.use_version(number, "Li")
        self.assertEqual(self.incidents.learned.in_use(), number)
        self.incidents.use_version(None, "Wang")
        self.assertIsNone(self.incidents.learned.in_use())
        uses = self.incidents.learned.list()["uses"]
        self.assertEqual([(use["version"], use["person"]) for use in uses], [(number, "Li"), (None, "Wang")])
        self.assertTrue(all(use["at"] for use in uses))

    def test_refused_versions(self):
        for name, value, text in (("missed", 2, "misses more failures"), ("false", 2, "more false warnings"),
                                  ("days", 3.0, "does not warn earlier")):
            number = self.incidents.learned.add({"table": {}, "runs": 1, "seed": 1, "models": ["X"], "metrics": []},
                                                {**GOOD, "learned": {**GOOD["learned"], name: value}}, "Li", MADE)
            self.assertEqual(self.problems(self.incidents.use_version, number, "Li")[0][0], "refused.version_not_better")
            self.assertIn(text, self.run_aco("learned", "--lang", "en")[1])
        self.assertEqual(self.run_aco("learned", "--use", "1", "--by", "Li")[0], 1)

    def test_commands(self):
        for language, text in (("en", "Nothing has been learned"), ("zh-CN", "aco learn")):
            self.assertIn(text, self.run_aco("learned", "--lang", language)[1])
        with mock.patch.object(Simulation, "learn", lambda area, *_, **__: area.incidents.learned.add(
                {"table": {}, "runs": 8, "seed": 1, "models": ["X"], "metrics": []}, GOOD, "Li", MADE)):
            code, out, error = self.run_aco("learn", "--runs", "1", "--by", "Li")
        self.assertEqual((code, error), (0, ""))
        self.assertIn("learned --use 1", out)
        self.assertEqual(self.run_aco("learned", "--use", "1", "--by", "Li")[0], 0)
        self.assertIn("(in use)", self.run_aco("learned")[1])
        self.assertEqual(self.run_aco("learned", "--stop", "--by", "Li")[0], 0)
        self.assertNotIn("(in use)", self.run_aco("learned")[1])

    def test_wrong_settings(self):
        for change, item in ((lambda content: content.update(days=0), "days"),
                             (lambda content: content.update(type="x"), "type"),
                             (lambda content: content["costs"].pop("missed"), "costs"),
                             (lambda content: content.update(cases=content["cases"][:4]), "cases"),
                             (lambda content: content["cases"][0].update(change="x"), "cases"),
                             (lambda content: content["repair"]["cost"].update(failure="x"), "repair.cost"),
                             (lambda content: content["repair"]["minutes"].pop("other"), "repair.minutes")):
            path = self.catalogue / "learned.json"
            kept = path.read_text(encoding="utf-8")
            self.change_file("learned", change)
            found = self.problems(learned.read_learned, self.catalogue, self.graph_area.types.resources)
            self.assertEqual([values["item"] for _, values in found], [item])
            path.write_text(kept, encoding="utf-8")


class Warnings(BeltReadings):
    site = mock.MagicMock()

    def use(self, warns, **changes):
        content = {"table": table(warns), "runs": 16000, "seed": 1, "metrics": METRICS,
                   "models": [self.signals.resources[BELT]["fields"]["model"]], **changes}
        number = self.incidents.learned.add(content, GOOD, "Li", MADE)
        self.incidents.use_version(number, "Li")

    def opinion(self, now):
        return self.incidents.learned.opinion(self.number, BELT, now)

    def steps(self, since, until, **factors):
        """Like go(), and then the actions."""
        for at in range(since, until, 300):
            self.go(at, at + 1, **factors)
            self.actions.step(self.number, at, self.site)

    def orders(self):
        return [one["reason"][0] for item in self.actions.work_orders() for one in item["changes"]]

    @staticmethod
    def worse(at, rate=0.1):
        return 1 + rate * max(0, at - NOW) / DAY

    def test_only_the_learned_method_warns(self):
        self.use(lambda worst, *_: worst >= 3)  # more than 0.7 times a clear change
        self.act()
        self.write(NOW - 7 * DAY, NOW)
        self.steps(NOW, NOW + 2 * DAY, vibration=self.worse)
        found, = self.incidents.list(self.number)
        self.assertEqual((found["cause"], found["cause_kind"]), (BELT, "declining"))
        shown = self.incidents.show(found["number"])
        self.assertTrue(shown["learned"]["alone"], shown["learned"])
        self.assertEqual((shown["advice"]["do"], shown["advice"]["reason"]), ("inspect", "learned"))
        self.assertEqual(times.parse(shown["advice"]["by"]) - times.parse(shown["learned"]["warning"]["since"]), datetime.timedelta(1))
        self.assertEqual(self.actions.list(), [])
        self.assertEqual(self.orders(), ["work_order.unknown_cause", "work_order.learned"])  # first only a high vibration
        row = self.actions.store.rows("SELECT * FROM actions_work_order")[-1]
        self.assertTrue(0 < row["due"] - json.loads(row["changes"])[-1]["at"] <= DAY)
        for language, texts in (("en", ("Learned from simulated equipment", "have to inspect it first")),
                                ("zh-CN", ("仿真设备",))):
            out = self.run_aco("incident", "1", "--lang", language)[1]
            for text in texts:
                self.assertIn(text, out)
        # The rule joins: the same incident, and now a change to the standby line may be proposed.
        self.steps(NOW + 2 * DAY, NOW + 4 * DAY, vibration=self.worse)
        self.assertEqual(len(self.incidents.list(self.number)), 1)
        shown = self.incidents.show(found["number"])
        self.assertFalse(shown["learned"]["alone"])
        self.assertEqual(sum(alert["kind"] == "declining" for alert in shown["alerts"]), 1)
        self.assertIn("the trend rule warns too", self.run_aco("incident", "1")[1])
        self.assertEqual(self.orders()[2:], ["work_order.standby_alert"])  # nothing is known of the standby
        self.assertNotEqual(shown["advice"]["reason"], "learned")

    def test_a_person_confirms_the_learned_warning(self):
        self.use(lambda worst, *_: worst >= 3)
        self.act()
        self.write(NOW - 7 * DAY, NOW)
        self.steps(NOW, NOW + 2 * DAY, vibration=self.worse)
        self.assertEqual((self.actions.list(), len(self.orders())), ([], 2))
        self.incidents.confirm_cause(1, BELT, "Zhao")
        self.steps(NOW + 2 * DAY, NOW + 2 * DAY + HOUR, vibration=self.worse)
        self.assertEqual(self.orders()[2:], ["work_order.standby_alert"])

    def test_the_rule_warns_while_the_learned_method_watches(self):
        self.use(lambda *_: False)
        self.write(NOW - 7 * DAY, NOW)
        self.go(NOW, NOW + 4 * DAY, vibration=self.worse)
        found, = self.incidents.list(self.number)
        shown = self.incidents.show(found["number"])
        self.assertEqual((shown["cause_kind"], shown["learned"]["opinion"]["state"]), ("declining", "watches"))
        self.assertIn("does not warn of wear and keeps watching", self.run_aco("incident", "1")[1])

    def test_no_advice(self):
        now = NOW + HOUR
        self.write(NOW - 2 * DAY, now)
        self.assertIsNone(self.opinion(now))  # no version is in use
        self.use(lambda *_: False)
        self.assertEqual(self.opinion(now)["reason"], "learning")
        self.use(lambda *_: False, models=["other"])
        self.assertEqual(self.opinion(now)["reason"], "model")
        self.use(lambda *_: False, metrics=[*METRICS, "noise"])
        self.assertEqual(self.opinion(now)["reason"], "missing")
        self.assertIsNone(self.incidents.learned.opinion(self.number, "mec:escalator:es-01", now))
        self.write(NOW - 7 * DAY, NOW - 2 * DAY)
        self.incidents.normals.forget(self.number, BELT)
        self.use(lambda *_: False, table={})
        self.assertEqual(self.opinion(now)["reason"], "unknown")
        self.use(lambda *_: False)
        self.assertEqual((self.opinion(now)["state"], self.opinion(now)["reason"]), ("watches", None))
        self.assertIn("keeps watching", self.run_aco("condition", BELT)[1])
        later = now + DAY  # no readings since then
        self.signals.move_clock(self.number, later)
        self.assertEqual(self.opinion(later)["reason"], "missing")


class Advice(unittest.TestCase):
    """Each row of the table in design.md, with costs by hand: a repair 2, 5 or 8, an unused day 0.4, a failure 60."""
    SETTINGS = {"minutes": {"escalator": 180, "other": 120}, "watch_days": 7,
                "cost": {"low": 2, "normal": 5, "peak": 8, "unused_day": 0.4, "failure": 60}}

    def advise(self, days=None, no_estimate=None, alone=None, free=(), load="normal"):
        signals = mock.Mock(**{"flight_load.return_value": load, "free_times.return_value": list(free)})
        left = None if days is None else {"earliest": NOW + round(days * DAY)}
        found = advice.repair_advice(signals, self.SETTINGS, 1, BELT, NOW, alone, {"left": left, "no_estimate": no_estimate})
        self.asked = signals.free_times.call_args
        return found

    def test_inspect(self):
        found = self.advise(days=3, alone=NOW - HOUR)
        self.assertEqual((found["do"], found["reason"], found["by"]), ("inspect", "learned", NOW - HOUR + DAY))
        found = self.advise(no_estimate="too_little")
        self.assertEqual((found["do"], found["reason"]), ("inspect", "too_little"))

    def test_watch(self):
        found = self.advise(days=8)
        self.assertEqual((found["do"], found["reason"], found["cost"]), ("watch", "far", {"now": 8.2, "later": None, "failure": 60}))

    def test_repair(self):
        first, last = (NOW + DAY, NOW + DAY + 3 * HOUR, True), (NOW + 4 * DAY, NOW + 4 * DAY + 3 * HOUR, False)
        found = self.advise(days=5, free=[first, last])
        self.assertEqual(self.asked.args, (1, BELT, 120 * 60, NOW + 5 * DAY))
        self.assertEqual([found[name] for name in ("do", "reason", "at", "until", "free")], ["repair", "quiet", *last])
        self.assertEqual(found["cost"], {"now": 7.0, "later": 2.4, "failure": 60})  # 5 + 5 x 0.4, and 2 + 1 x 0.4
        self.assertEqual(self.advise(days=5, free=[last], load="unknown")["cost"]["now"], 10.0)
        found = self.advise(days=1)
        self.assertEqual([found[name] for name in ("do", "reason", "at")], ["repair", "no_quiet", NOW])
        self.assertEqual(found["cost"], {"now": 5.4, "later": None, "failure": 60})
        found = self.advise(no_estimate="reached")
        self.assertEqual([found[name] for name in ("do", "reason", "at")], ["repair", "reached", NOW])
