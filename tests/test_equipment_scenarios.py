"""Changing to the standby line, the escalators, and the rules for safety-critical equipment."""
import json
import sqlite3
import unittest
from unittest import mock

from aco.actions import goals, lines
from aco.pkg import times
from aco.simulation.plant import Plant

from .support import BELT, HOUR, NOW, Airport, BeltReadings, slow

LINE, OTHER, STANDBY = (f"mec:conveyor-line:{name}" for name in "abs")
SPARE = "mec:conveyor:cv-t3-007"  # in the place of BELT
SORTERS = ["mec:sorter:st-1", "mec:sorter:st-2"]
STEPS, OTHER_STEPS = "mec:escalator:es-01", "mec:escalator:es-02"
BELTS = ["mec:controller:baggage-1", "mec:controller:baggage-2",
         *(f"mec:conveyor:cv-t3-{number:03}" for number in range(1, 13)), *SORTERS]
FAILURE = "drive-bearing-worn"


class Change(Airport):
    """A worn conveyor whose line is replaced. The run until the proposal is made once for all tests."""
    waiting = None

    def setUp(self):
        super().setUp()
        self.quick(BELTS)
        self.change_file("scenarios/conveyor-wear", lambda content: content.update(minutes=4 * 1440))
        if Change.waiting is None:
            self.incidents.load_failures("Li")
            self.act()
            self.assertEqual(self.simulation.run("conveyor-wear")["state"], "waiting")
            self.close_all()
            with sqlite3.connect(self.database) as db:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            db.close()
            Change.waiting = self.database.read_bytes()
        else:
            self.close_all()
            for name in ("-wal", "-shm"):
                self.database.with_name(self.database.name + name).unlink(missing_ok=True)
            self.database.write_bytes(Change.waiting)
        self.open()

    def approve(self):
        self.incidents.confirm_cause(1, BELT, "Zhao")
        if self.actions.approve(1, "Zhao"):
            self.actions.approve(1, "Sun")

    def values(self, resource, metric, since, minutes):
        return [item.value for item in self.signals.readings(1, resource, metric, since, since + minutes * 60, 2**62)]

    def carried_out(self):
        return int(times.parse(next(item["at"] for item in self.actions.show(1)["records"]
                                    if item["kind"] in ("carried_out", "not_completed"))).timestamp())

    @slow
    def test_whole_loop(self):
        proposal = self.actions.show(1)
        self.assertEqual((proposal["state"], proposal["targets"], proposal["standby"]), ("rehearsed", [LINE], STANDBY))
        self.assertEqual(proposal["line"]["loses"], [f"mec:sorting-exit:{number:02}" for number in range(1, 5)])
        self.assertGreater(proposal["line"]["delayed"], 0)
        self.assertEqual(proposal["line"]["alone"], [OTHER])
        self.assertIn("apt:service:baggage-sorting", proposal["services"])
        self.assertEqual(self.problems(self.actions.approve, 1, "Zhao")[0][0], "refused.action_cause")
        self.approve()
        self.assertTrue(self.simulation.go_on()["score"]["right"])
        shown, proposal = self.incidents.show(1), self.actions.show(1)
        self.assertEqual((proposal["state"], shown["state"], shown["priority"]), ("verified", "closed", "P1"))
        self.assertEqual({alert["ended_by"] for alert in shown["alerts"]}, {"out_of_use"})
        self.assertEqual(len(self.incidents.list(1)), 1)  # the line that stands still raises no alert
        order = self.actions.work_orders(incident=1)[-1]
        self.assertEqual((order["reason"][0], order["resource"], order["state"], order["quiet"]),
                         ("work_order.repair", BELT, "open", None))
        began = self.carried_out()
        self.assertEqual(self.values(SPARE, "speed", began, 0), [0])
        self.assertGreater(min(self.values(SPARE, "speed", began + 300, 60)), 1.9)
        self.assertEqual(max(self.values(BELT, "speed", began + 300, 60)), 0)
        self.assertGreater(max(self.values(SPARE, "load", began + 300, 60)), 0)
        self.assertEqual(self.incidents.condition(1, BELT)[0]["reason"], "standing")
        for language, texts in (("en", ("taken out of use",)), ("zh-CN", ("已停用",))):
            output = self.run_aco("incident", "1", "--lang", language)[1]
            for text in texts:
                self.assertIn(text, output)
            self.assertEqual(self.run_aco("work-order", str(order["number"]), "--lang", language)[::2], (0, ""))
        output = self.run_aco("action", "1")[1]
        for text in ("No more baggage reaches: Sorting exit 1", "Bags that will wait for about 2 min",
                     "Without a standby until the change back: Conveyor line B", "Rehearsal: all goals are reached",
                     "before the action"):
            self.assertIn(text, output)
        self.reviews.update()
        self.assertEqual(self.reviews.show(1)["incident"], 1)

    def stored(self, change):
        """Changes the scenario of the waiting run."""
        content = json.loads(self.simulation.store.rows("SELECT content FROM simulation_run")[0]["content"])
        change(content, round((self.signals.run(1)["now"] - NOW) / 60))
        self.simulation.store.db.execute("UPDATE simulation_run SET content = ?", (json.dumps(content),))

    def undone(self):
        shown = self.actions.show(1)
        self.assertEqual(shown["state"], "undone")
        self.assertEqual(self.incidents.show(1)["state"], "open")
        self.assertNotIn("out_of_use", {alert["ended_by"] for alert in self.incidents.show(1)["alerts"]})
        self.assertIn("work_order.undone", [item["reason"][0] for item in self.actions.work_orders(incident=1)])
        now = self.signals.run(1)["now"]
        self.assertGreater(self.values(BELT, "speed", now - 300, 5)[-1], 1.9)
        self.assertEqual(self.values(SPARE, "speed", now - 300, 5)[-1], 0)
        self.assertEqual(self.incidents.replacing(1), set())
        return [item["kind"] for item in shown["records"]]

    @slow
    def test_missed_goal(self):
        self.approve()
        self.stored(lambda content, now: content["faults"].append(
            {"fault": "own", "target": SORTERS[1], "at_minute": now + 6, "minutes": None, "strength": 1, "spread": False,
             "effects": {"name": "故障", "target": {"metrics": {"sorting_success": {"to": 98}}}}}))
        self.simulation.go_on(minutes=60)
        self.assertIn("check_failed", self.undone())
        self.assertIn("lowest 98 %, needed at least 99.5 %: not reached", self.run_aco("action", "1")[1])

    @slow
    def test_standby_does_not_run(self):
        self.approve()
        self.stored(lambda content, now: content["faults"].append(
            {"fault": "own", "target": SPARE, "at_minute": now + 5, "minutes": None, "strength": 1, "spread": False,
             "effects": {"name": "故障", "target": {"metrics": {"vibration": {"factor": 1}}}}}))
        self.simulation.go_on(minutes=60)
        self.assertIn("not_completed", self.undone())
        self.assertGreater(min(self.values(BELT, "speed", self.carried_out(), 30)), 1.9)  # it never stopped

    @slow
    def test_standby_fails_while_the_proposal_waits(self):
        self.approve()
        with mock.patch.object(lines, "ready_standby", lambda *_: (None, ["work_order.standby_used", {"id": STANDBY}])):
            self.simulation.go_on(minutes=10)
        self.assertEqual(self.actions.show(1)["state"], "outdated")
        order = self.actions.work_orders(incident=1)[-1]
        self.assertEqual((order["reason"][0], order["resource"]), ("work_order.standby_used", BELT))
        since, until = (int(times.parse(order["quiet"][name]).timestamp()) for name in ("at", "until"))
        self.assertEqual(self.signals.flight_load(1, (since + until) // 2), "low")


class Rules(Airport):
    def test_ready_standby(self):
        self.open()
        incidents = mock.Mock(**{"replacing.return_value": set(), "state.return_value": "normal"})

        def found():
            ready, reason = lines.ready_standby(self.graph_area, incidents, 1, LINE)
            return ready or reason[0]
        self.assertEqual(found(), STANDBY)
        incidents.state.side_effect = lambda run, part: "abnormal" if part == SPARE else "normal"
        self.assertEqual(found(), "work_order.standby_alert")
        incidents.replacing.return_value = {"mec:conveyor:cv-t3-005"}
        self.assertEqual(found(), "work_order.standby_used")
        with mock.patch.object(self.graph_area, "standbys", lambda line: {STANDBY: "in_service"}):
            self.assertEqual(found(), "work_order.standby_none")

    def test_old_line_stops_last(self):
        self.open()
        plant = Plant(self.simulation.files, self.simulation.files.scenario("conveyor-wear"), 1, self.graph_area.paths())

        def state(at):
            return [(plant.lines.runs(item, at), plant.lines.carries(item, at)) for item in (BELT, SPARE)]
        before, after = [(True, BELT), (False, None)], [(False, None), (True, BELT)]
        self.assertEqual(state(NOW), before)
        self.assertTrue(plant.operate("use_standby", LINE, NOW))
        self.assertEqual(state(NOW + 29), before)
        self.assertEqual(state(NOW + 60), [(True, None), (True, BELT)])
        self.assertEqual(state(NOW + 120), after)
        self.assertFalse(plant.operate("use_standby", LINE, NOW + 200))
        self.assertTrue(plant.operate("use_main", LINE, NOW + 1000))
        self.assertEqual(state(NOW + 1060), [(True, BELT), (True, None)])
        self.assertEqual(state(NOW + 1120), before)

    def test_each_goal(self):
        line = {"parts": ["x:belt:1"], "standby_parts": ["x:belt:2"]}
        wanted = [{"of": "fed", "types": ["sorter"], "metric": "success", "at_least": 99.5},
                  {"of": "standby", "metric": "bags", "fewer_than_before": True},
                  {"of": "target", "metric": "speed", "at_most": 0.1}]
        placed = goals.placed(wanted, line, ["x:sorter:1", "x:exit:1"])
        good = {("x:sorter:1", "success"): [99.6, 99.9], ("x:belt:2", "bags"): [3, 4], ("x:belt:1", "speed"): [0, 0]}

        def judge(before=5, **changes):
            found = {point: changes.get(point[1], values) for point, values in good.items()}
            result = goals.judge(placed, line["parts"], found, {("x:belt:1", "bags"): [before]}, lambda *_: 2)
            return result["recovered"], [goal["metric"] for goal in result["goals"] if not goal["met"]], result["missing"]
        self.assertEqual(judge(), (True, [], 0))
        self.assertEqual(judge(success=[99.4, 100]), (False, ["success"], 0))
        self.assertEqual(judge(before=3.5), (False, ["bags"], 0))
        self.assertEqual(judge(speed=[0, 1]), (False, ["speed"], 0))
        self.assertEqual(judge(speed=[0]), (False, [], 1))
        self.assertEqual(judge(success=[])[:2], (False, ["success"]))

    def test_wrong_files_are_refused(self):
        def wrong(file, change):
            path = self.catalogue / f"{file}.json"
            original = path.read_bytes()
            self.change_file(file, change)
            (_, values), = self.problems(self.open)
            path.write_bytes(original)
            return values["item"]
        runbook = "runbooks/use-standby-line"
        for value in ([], [{"of": "target", "metric": "speed"}], [{"of": "x", "metric": "speed", "at_most": 1}],
                      [{"of": "target", "metric": "speed", "at_most": 1, "at_least": 1}]):
            self.assertEqual(wrong(runbook, lambda content: content.update(goals=value)), "goals")
        self.assertEqual(wrong(runbook, lambda content: content.pop("goals")), "goals")
        self.assertEqual(wrong(runbook, lambda content: content.update(loses=["x"])), "loses")
        self.assertEqual(wrong(runbook, lambda content: content.update(delay={})), "delay")
        self.assertEqual(wrong(runbook, lambda content: content.update(quiet_time=0)), "quiet_time")
        for value in ({}, {"low": "x"}, {"more": 1}, 15):
            self.assertEqual(wrong("metrics/escalator", lambda content: content["handrail_speed"].update(safety_limit=value)),
                             "handrail_speed.safety_limit")
        self.assertEqual(wrong("metrics/sorter", lambda content: content["sorting_success"].pop("limit")),
                         "sorting_success.fixed")
        self.open()
        for value in ({"each_day": []}, {"each_day": [{"from_minute": 1440, "load": "low"}]}, {"each_week": []}):
            name = self.scenario("escalator-chain", flight_load=value)
            self.assertEqual(self.problems(self.simulation.files.scenario, name)[0][1]["item"], "flight_load")


class NoStandby(Airport):
    @slow
    def test_fault_in_the_standby_line(self):
        self.quick(BELTS)
        self.incidents.load_failures("Li")
        self.change_file("scenarios/conveyor-wear-no-standby", lambda content: content.update(minutes=4 * 1440))
        self.run_scenario("conveyor-wear-no-standby")
        self.assertTrue(self.result["score"]["right"], self.result)
        self.assertEqual(self.actions.list(), [])
        order = self.actions.work_orders(incident=2)[-1]
        self.assertEqual(order["reason"], ["work_order.standby_alert", {"id": STANDBY, "part": "mec:conveyor:cv-t3-006"}])
        # the airport is closed at night: there is a time when no flight needs the line, with a low load
        since, until = (int(times.parse(order["quiet"][name]).timestamp()) for name in ("at", "until"))
        self.assertEqual(self.signals.flight_load(1, (since + until) // 2), "low")
        self.assertIn("when no flight needs it", self.run_aco("work-order", str(order["number"]))[1])


class Standing(BeltReadings):
    def test_a_stop_ends_no_alert(self):
        """Only a verified change does."""
        self.write(NOW - 7 * 24 * HOUR, NOW)
        self.go(NOW, NOW + HOUR, vibration=1.6)
        self.assertEqual([alert["ended"] for alert in self.incidents.show(1)["alerts"]], [None])
        self.go(NOW + HOUR, NOW + 2 * HOUR, vibration=0, speed=0, motor_current=0, load=0)
        alert = next(item for item in self.incidents.show(1)["alerts"] if item["metric"] == "vibration")
        self.assertEqual((alert["ended"], alert["ended_by"]), (None, None))


class Escalators(Airport):
    def test_worn_chain(self):
        self.quick(BELTS)
        self.act()
        self.incidents.load_failures("Li")
        shown = self.run_scenario("escalator-chain")
        self.assertTrue(self.result["score"]["right"], self.result)
        self.assertEqual(shown["failure"]["fits"][0]["failure"], "drive-chain-worn")
        self.assertEqual(self.actions.show(1)["state"], "advised")
        order = next(item for item in self.actions.work_orders() if item["reason"][0] == "work_order.advice")
        self.assertIn("Guide passengers", order["steps"][1]["en"])
        self.assertEqual(self.signals.flight_load(1, int(times.parse(order["quiet"]["at"]).timestamp())), "low")
        self.assertEqual(self.signals.store.rows("SELECT * FROM simulation_operation"), [])
        # Nobody can make ACO operate it.
        for call in ((self.actions.approve, 1, "Zhao"), (self.actions.request, 1, "close-escalator", "Zhao"),
                     (self.actions.request, 1, "use-standby-line", "Zhao")):
            self.assertEqual(self.problems(*call), [("refused.only_people", {"id": STEPS})])
        self.assertEqual(self.actions.show(1)["records"][-1]["reason"][0], "refused.only_people")
        self.assertEqual([item["runbook"] for item in self.incidents.show(1)["events"] if item["kind"] == "refused"],
                         ["close-escalator", "use-standby-line"])
        for language, text in (("en", "only people on site may do this"), ("zh-CN", "只能由现场人员执行")):
            self.assertIn(text, self.run_aco("incident", "1", "--view", "business", "--lang", language)[1])

    def test_handrail_at_low_flight_load(self):
        self.open()
        self.collection.load("Li")
        fault = {"fault": "handrail-slow", "target": STEPS, "at_minute": 60, "minutes": None}
        shown = self.run_scenario(self.scenario("escalator-handrail", minutes=120, faults=[fault]))
        self.assertTrue(self.result["score"]["right"], self.result)
        began = NOW + HOUR
        self.assertEqual(self.signals.flight_load(1, began), "low")
        self.assertEqual(shown["alerts"][0]["kind"], "unsafe")
        self.assertEqual(shown["why"][-1], {"rule": "safety_limit", "gives": "P0"})
        raised = next(item for item in shown["events"] if item["kind"] == "priority" and item["after"] == "P0")
        self.assertEqual(times.parse(raised["at"]).timestamp(), began)
        order = self.actions.work_orders()[0]
        self.assertEqual((order["reason"][0], times.parse(order["created"]).timestamp(), order["quiet"]),
                         ("work_order.unsafe", began, None))
        self.assertIn("Close it now", self.run_aco("work-order", "1")[1])
        self.assertIn("beyond its safety limit", self.run_aco("incident", "1")[1])
        now = self.signals.run(1)["now"]
        self.assertIsNotNone(self.actions._quiet(1, now, "mec:escalator:es-01", 180)["at"])
        self.assertIsNone(self.actions._quiet(1, now + 10 * 24 * HOUR, "mec:escalator:es-01", 180)["at"])

    def test_findings_for_the_same_model(self):
        self.open()
        self.collection.load("Li")
        self.incidents.load_failures("Li")
        for _ in range(3):
            self.run_scenario(self.scenario("escalator-handrail", minutes=30, faults=[
                {"fault": "handrail-slow", "target": STEPS, "at_minute": 5, "minutes": None}]))
        self.assertEqual(self.incidents.show(3)["same_model"]["findings"], [])
        self.assertIn("No finding yet on other resources", self.run_aco("incident", "3")[1])
        for number, resource, found in ((1, OTHER_STEPS, "drive-chain-worn"), (2, BELT, "other")):
            self.incidents.found(number, resource, found, number, "x", "Zhao")
        shown = self.incidents.show(3)["same_model"]
        self.assertEqual([(item["found"], item["count"], item["resource"], item["work_order"])
                          for item in shown["findings"]], [("drive-chain-worn", 1, OTHER_STEPS, 1)])
        self.assertIn("Worn drive chain, cases: 1", self.run_aco("incident", "3")[1])
        self.assertEqual(self.incidents.show(1)["same_model"]["findings"], [])  # its own does not count


class Baggage(Airport):
    def test_a_conveyor_fault_reaches_the_sorting_service(self):
        self.open()
        found = self.graph_area.impact(BELT)
        self.assertEqual([item["id"] for item in found["services"]], ["apt:service:baggage-sorting"])
        self.assertEqual(len([item for item in found["resources"] if ":sorting-exit:" in item["id"]]), 4)
        self.assertEqual(self.graph_area.whole(BELT), LINE)
        self.assertEqual(self.graph_area.fed(self.graph_area.parts(STANDBY)), SORTERS[1:])
        self.assertEqual(self.graph_area.replaces(STANDBY), [LINE, OTHER])


if __name__ == "__main__":
    unittest.main()
