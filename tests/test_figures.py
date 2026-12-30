"""Figures over several runs, goals, comparisons and repeated faults."""
import json

from aco.pkg import times
from aco.reviews import figures
from aco.web.runs import Runs as Background
from aco.web.twins import Twins

from .support import Case, slow
from .test_actions import DATABASE, GATEWAY
from .test_reviews import Closed

T0 = "2026-12-12T00:10:00Z"


def made(**changes):
    return {"incident": 1, "run": 1, "cause": DATABASE, "confidence": 1, "result": "likely", "wear": False, "known": True, "detect_s": 60,
            "recover_s": 600, "lasted_s": 600, "approvals_s": 0, "alerts": 4, "right": True, "actions": [], "agreement": None,
            **changes}


SETTINGS = {"detect_minutes": 2, "cause_share": 0.8, "approval_minutes": 3, "agreement_warn_share": 0.9,
            "agreement_least": 10}


class Calculation(Case):
    def test_by_hand(self):
        facts = [made(actions=[{"action": 1, "verified": True, "undone": False}, {"action": 2, "verified": False, "undone": True}]),
                 made(incident=2, run=2, detect_s=300, recover_s=None, alerts=1, right=False),
                 made(incident=3, run=3, detect_s=None, recover_s=1200, alerts=1, right=None, known=False),
                 made(incident=4, run=4, wear=True, detect_s=2 * 86400, recover_s=3 * 86400, alerts=2, right=None)]
        found = figures.calculate(facts, [], 0, SETTINGS)
        self.assertEqual({name: (item["value"], item["from"], item["left_out"]) for name, item in found.items()}, {
            "detect": (180, 2, 1), "recover": (900, 2, 1), "alerts": (2, 4, 0), "cause": (0.5, 2, 2), "agreement": (None, 0, 4), "actions": (0.5, 2, 0),
            "undone": (0.5, 2, 0), "repeats": (None, 0, 4), "wear": (2, 1, 0)})
        goals = figures.goals(found, facts, lambda fact: None, SETTINGS)
        self.assertEqual([goals[name]["state"] for name in ("detect", "cause", "recover")], ["missed", "missed", "not_available"])
        self.assertEqual(goals["recover"]["missing"], [1])
        for lasted, state in ((601, "met"), (600, "missed")):
            goal = figures.goals(found, facts, lambda fact: made(lasted_s=lasted), SETTINGS)["recover"]
            self.assertEqual((goal["state"], goal["with_s"], goal["without_s"]), (state, 600, lasted))

    def test_nothing_to_calculate_from(self):
        found = figures.calculate([], [], 0, SETTINGS)
        self.assertEqual({item["value"] for item in found.values()}, {None})
        self.assertEqual({goal["state"] for goal in figures.goals(found, [], None, SETTINGS).values()}, {"not_available"})

    def test_agreement(self):
        def facts(agreed, others):
            return [made(incident=number, agreement="first" if number <= agreed else "other")
                    for number in range(1, agreed + others + 1)] + [made(incident=99)]

        found = figures.agreement(facts(19, 1), SETTINGS)
        self.assertEqual((found["value"], found["from"], found["left_out"], found["warn"]), (0.95, 20, 1, True))
        self.assertEqual(found["entries"][-1], {"incident": 20, "run": 1, "agreement": "other", "value": 0})
        self.assertFalse(figures.agreement(facts(9, 1), SETTINGS)["warn"])
        few = figures.agreement(facts(9, 0), SETTINGS)
        self.assertEqual((few["value"], few["from"], few["warn"]), (None, 9, False))

    def test_time_for_approvals(self):
        def action(*steps):
            at = int(times.parse(T0).timestamp())
            return [{"at": T0, "records": [{"kind": kind, "at": times.text(at + seconds)} for kind, seconds in steps]}]
        for steps, missing in (((("approved", 0),), 180), ((("approved", 100),), 80), ((("approved", 500),), 0), ((("carried_out", 0),), 0),
                               ((("approved_once", 0), ("approved", 200)), 180), ((("approved_once", 0), ("approved", 0)), 360)):
            self.assertEqual(figures.waited(action(*steps), 180, None), missing, steps)
        self.assertEqual(figures.waited(action(("approved", 10)), 180, int(times.parse(T0).timestamp())), 0)  # it was over before

    def test_time_for_confirming_the_cause(self):
        at = int(times.parse(T0).timestamp())
        shown = {"confirmed": {"at": times.text(at + 100)}}
        self.assertEqual([figures.confirming(shown, *values) for values in ((at, 180, None), (at - 500, 180, None), (None, 180, None),
                                                                            (at, 180, at + 50))], [80, 0, 0, 0])
        self.assertEqual(figures.confirming({"confirmed": None}, at, 180, None), 0)

    def test_periods(self):
        self.assertEqual([figures.parse(text) for text in ("3", "1-5")], [(3, 3), (1, 5)])
        for text in ("", "0", "5-2", "1-", "-3", "a", "1-2-3"):
            self.assertEqual(self.problems(figures.parse, text)[0][0], "refused.bad_runs", text)


class Runs(Closed):
    def test_fixed_limits_and_without_actions(self):
        self.closed()
        fixed = self.simulation.run("configuration-fault", limits="fixed")
        self.actions.approve(self.actions.waiting(2)[0], "Zhao")
        self.simulation.go_on()
        self.again()  # the settings of a run are kept for the next start of the program
        shown = self.incidents.show(self.incidents.list(2)[0]["number"])
        self.assertEqual({alert["kind"] for alert in shown["alerts"]}, {"over_limit"})
        self.assertEqual((fixed["run"], len(shown["alerts"])), (2, 11))
        self.assertEqual(self.simulation.run("configuration-fault", actions=False)["state"], "finished")
        self.assertEqual((self.actions.list(run=3), self.actions.work_orders(run=3)), ([], []))
        without = self.incidents.list(3)[0]["number"]
        self.assertEqual({alert["kind"] for alert in self.incidents.show(without)["alerts"]}, {"out_of_range"})
        self.assertEqual(self.refused(self.actions.request, without, "undo-configuration", "Zhao"), "refused.run_ended")

        found = self.reviews.figures()
        self.assertEqual((found["runs"], found["incidents"], found["left_out"]["comparison"]), ([1], 1, 2))
        self.assertEqual([found["figures"][name]["value"] for name in ("detect", "recover", "alerts", "cause", "actions", "undone")],
                         [45, 375, 12, 1, 1, 0])
        self.assertEqual(found["figures"]["recover"]["entries"], [{"incident": 1, "run": 1, "value": 375}])
        self.assertEqual(found["goals"]["recover"], {"state": "met", "with_s": 375, "without_s": 645, "from": 1, "missing": []})

        compared = self.reviews.compare(1, 2)
        self.assertEqual(compared["differences"], [{"setting": "limits", "values": ["usual", "fixed"]}])
        self.assertEqual([(side["detect_s"], side["alerts"], side["incidents"], side["cause"]) for side in compared["sides"]],
                         [(45, 12, 1, DATABASE), (45, 11, 1, DATABASE)])
        self.assertEqual([side["recover_s"] for side in self.reviews.compare(1, 3)["sides"]], [375, 645])

        for tag, text in (("en", "Based on simulated data"), ("zh-CN", "基于模拟数据")):
            for command in (("figures",), ("figures", "--show", "recover"), ("compare", "1", "2")):
                self.assertIn(text, self.run_aco(*command, "--lang", tag)[1])
                file = self.folder / f"{tag}{len(command)}{command[0]}.md"
                self.assertEqual(self.run_aco(*command, "--export", str(file), "--lang", tag)[0], 0)
                self.assertIn(text, file.read_text(encoding="utf-8"))
                self.assertTrue(json.loads(self.run_aco(*command, "--json")[1])["simulated"])
        out = self.run_aco("figures", "1", "2-3")[1]
        self.assertIn("Time to detect: 45 s (incidents: 1) | not available", out)
        self.assertIn("Incident 1 of run 1: 6 min 15 s", self.run_aco("figures", "--show", "recover")[1])
        self.assertEqual(self.run_aco("figures", "1", "2", "3")[0], 1)

    def test_summary_of_both_modes(self):
        """The time that ACO saved comes from the same scenario in both modes, without a special run."""
        self.closed()
        found = self.reviews.summary()
        self.assertEqual((found["saved"]["from"], found["again"]), (0, [{"run": 1, "scenario": "configuration-fault", "seed": 1}]))
        self.assertEqual((found["sides"]["act"]["runs"], found["sides"]["advice"]["runs"]), (1, 0))
        one = self.reviews.brought(1)
        self.assertEqual((one["with_run"], one["again"], self.reviews.brought(9)), (None, True, None))
        # ACO calculates the same run without actions itself: it says what a real one says, and adds no run
        twins = Twins((self.database, self.catalogue), Background(self.database, self.catalogue))
        twins.want(self.simulation.facts()[1])
        twins.thread.join(60)
        one = self.reviews.brought(1)
        self.assertEqual((one["saved"], one["calculated"], one["again"], one["failed"]), ({"with_s": 375, "without_s": 645, "from": 1}, True, False, False))
        self.assertEqual((one["side"]["recover"]["value"], one["other"]["recover"]["value"]), (375, 645))
        self.assertEqual((self.reviews.summary()["again"], len(self.simulation.runs())), ([], 1))
        self.reviews.store.keep_twin(1, self.simulation.facts()[1]["recorded"], None)
        self.assertTrue(self.reviews.brought(1)["failed"])
        self.actions.set_mode("advice", "Li")
        self.assertEqual(self.simulation.run("configuration-fault")["state"], "finished")
        self.simulation.run("configuration-fault", limits="fixed")  # not for the summary
        found = self.reviews.summary()
        self.assertEqual((found["saved"], found["again"]), ({"with_s": 375, "without_s": 645, "from": 1}, []))
        self.assertEqual({mode: (side["runs"], side["recover"]["value"], side["actions"]["value"]) for mode, side in found["sides"].items()},
                         {"act": (1, 375, 1), "advice": (1, 645, None)})
        self.assertGreater(found["sides"]["advice"]["orders"], 0)
        # Each of the two runs is compared with the other one, but not with the special run.
        for run, other, mode, recover in ((1, 2, "act", 375), (2, 1, "advice", 645)):
            one = self.reviews.brought(run)
            self.assertEqual((one["saved"], one["with_run"], one["mode"], one["again"], one["side"]["recover"]["value"]),
                             ({"with_s": 375, "without_s": 645, "from": 1}, other, mode, False, recover))
        self.assertEqual(self.reviews.figures()["goals"]["recover"]["state"], "met")

    @slow
    def test_warned_before_a_safety_limit(self):
        """Only people may act on a UPS, so ACO saves no fault time; it warns before the limit. A fire alarm has no limit."""
        self.open()
        self.collection.load("Li")
        self.simulation.run("ups-battery-hot")
        found, shown = self.reviews.summary(), self.incidents.show(1)
        limit = next(alert["started"] for alert in shown["alerts"] if alert["kind"] == "unsafe")
        ahead = (times.parse(limit) - times.parse(shown["opened"])).total_seconds()
        self.assertGreater(ahead, 3600)
        self.assertEqual(found["warned"], {"ahead_s": ahead, "before": 1, "from": 1})
        self.assertEqual((found["saved"]["from"], found["energy"]["from"]), (0, 0))
        self.assertEqual(self.reviews.brought(1)["warned"], found["warned"])

    @slow
    def test_energy_of_the_same_day(self):
        self.open()
        self.collection.load("Li")
        day = self.scenario("cooling-day", minutes=185)
        self.actions.set_mode("act", "Li")
        self.assertEqual(self.simulation.run(day)["state"], "waiting")
        self.actions.approve(1, "Zhao")
        while self.simulation.go_on()["state"] == "waiting":
            pass
        found = self.reviews.summary()
        self.assertEqual((found["energy"]["from"], found["energy"]["with_kwh"], [item["run"] for item in found["again"]]), (0, None, [1]))
        self.actions.set_mode("advice", "Li")
        self.simulation.run(day)
        found = self.reviews.summary()
        self.assertEqual((found["energy"]["from"], found["again"], found["saved"]["from"]), (1, [], 0))
        self.assertEqual([(self.reviews.brought(run)["energy"], self.reviews.brought(run)["with_run"]) for run in (1, 2)], [(found["energy"], 2), (found["energy"], 1)])
        self.assertLess(found["energy"]["with_kwh"], found["energy"]["without_kwh"])
        # the same as the readings at each moment
        cooling, since = self.signals.cooling, self.signals.run(2)["started"]
        course = cooling.course(2, since)
        self.assertEqual(len(course), 185 // 5)
        for at in (300, 3600, 11100):
            self.assertAlmostEqual(course[at][0], cooling.state(2, since + at)["energy_kw"])
        self.assertEqual(cooling.course(2, since), course)

    def test_summary_without_runs(self):
        self.open()
        found = self.reviews.summary()
        self.assertEqual((found["again"], found["saved"]["from"], found["sides"]["act"]["runs"]), ([], 0, 0))

    def test_runs_that_cannot_be_compared(self):
        self.closed()
        self.assertIn("aco run configuration-fault --seed 1 --without-actions", self.run_aco("figures")[1])
        self.closed()
        self.start("load-peak")
        self.start("configuration-fault", seed=2)
        for other, reason in ((2, "same_settings"), (3, "other_scenario"), (4, "run_unfinished"), (9, "unknown_run")):
            self.assertEqual(self.refused(self.reviews.compare, 1, other), f"refused.{reason}")
        self.actions.approve(self.actions.waiting(4)[0], "Zhao")
        self.simulation.go_on()
        self.assertEqual(self.refused(self.reviews.compare, 1, 4), "refused.other_seed")
        db = self.simulation.store.db
        db.execute("UPDATE simulation_run SET content = json_set(content, '$.minutes', 99) WHERE run = 2")
        self.assertEqual(self.refused(self.reviews.compare, 1, 2), "refused.other_content")
        db.execute("UPDATE simulation_run SET content = (SELECT content FROM simulation_run WHERE run = 1), settings = NULL WHERE run = 2")
        self.assertEqual(self.refused(self.reviews.compare, 1, 2), "refused.run_without_settings")
        self.assertEqual(self.reviews.figures("2")["incidents"], 1)  # older runs still count


class Repeats(Closed):
    def confirmed(self, cause=DATABASE):
        """A closed incident with a cause that a person confirmed, or with one that is only likely."""
        number = self.closed()
        if cause:
            self.incidents.store.update("incident", number, cause=cause, cause_kind="degraded", cause_by="Li", cause_at=0)
        return number

    def test_repeat_in_spite_of_a_rule(self):
        self.confirmed()
        rule = next(item["number"] for item in self.reviews.show(1)["records"] if item["kind"] == "change_rule")
        follow_up = self.reviews.accept(rule, "Zhao", owner="Zhao")
        self.confirmed(cause=None)  # only likely
        self.assertEqual((self.reviews.figures()["figures"]["repeats"]["value"], self.reviews.follow_ups()[0]["came_back"]), (0, []))
        self.assertEqual(self.refused(self.reviews.accept, rule, "Zhao"), "refused.record_accepted")
        self.confirmed(cause=GATEWAY)  # another cause
        self.assertEqual(self.reviews.figures()["figures"]["repeats"]["value"], 0)
        self.confirmed()
        found = self.reviews.figures()["figures"]["repeats"]
        self.assertEqual((found["value"], found["from"], found["left_out"]), (1, 3, 1))
        self.assertEqual([(item["incident"], item["earlier"], item["records"]) for item in found["entries"]], [(4, 1, [rule])])
        self.assertEqual(self.reviews.figures("1-3")["figures"]["repeats"]["value"], 0)
        for command in (("review", "1"), ("follow-ups",)):
            self.assertIn("the fault came back in incident 4", self.run_aco(*command)[1])
        self.assertIn("although this follow-up work was in effect", self.run_aco("figures", "--show", "repeats")[1])

        self.assertEqual(self.refused(self.reviews.accept, rule, "Qian"), "refused.role")
        self.assertEqual(self.reviews.accept(rule, "Zhao"), follow_up)  # it stays in effect
        self.assertEqual(self.reviews.follow_ups()[0]["came_back"], [])
        self.confirmed()
        self.assertEqual(self.reviews.follow_ups()[0]["came_back"], [5])
        self.reviews.decline(rule, "It did not help", "Zhao")
        self.assertIn("withdrawn", self.run_aco("follow-ups")[1])
        self.assertEqual(self.reviews.follow_ups()[0]["came_back"], [])

    def test_a_rule_that_came_later(self):
        self.confirmed()
        self.confirmed()
        rule = next(item["number"] for item in self.reviews.show(1)["records"] if item["kind"] == "change_rule")
        self.simulation.store.db.execute("UPDATE simulation_run SET recorded = '2026-01-01T00:00:00Z'")
        self.reviews.accept(rule, "Zhao")
        self.assertEqual(self.reviews.figures()["figures"]["repeats"]["entries"][0]["records"], [])
