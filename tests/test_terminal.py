"""Fence, staff doors, terminal lighting and the operations center."""
from .support import slow
from .test_actions import Recovery

ACCESS, BUILDING, OVERVIEW = "it:application:access-control", "it:application:building-control", "it:overview:apoc"
SECTION, FENCE, DOOR = "mec:fence-section:north-2", "mec:fence-controller:north", "mec:door:east-2"
RUNWAY = "mec:light-circuit:runway-edge"
HALLS = "mec:lighting-controller:halls"


class Terminal(Recovery):
    def setUp(self):
        super().setUp()
        self.act()
        self.collection.load("Li")

    def found(self):
        self.assertTrue(self.result["score"]["right"], self.result)
        return [self.incidents.show(item["number"]) for item in self.incidents.list(self.result["run"])]

    def reasons(self):
        return [one["reason"][0] for item in self.actions.work_orders(run=self.result["run"]) for one in item["changes"]]

    def recover(self, name, do, target):
        """ACO waits for an approval, then undoes the cause."""
        self.run_scenario(name)
        self.assertEqual(self.result["state"], "waiting")
        number = self.incidents.list(self.result["run"])[0]["number"]
        self.incidents.confirm_cause(number, target, "Zhao")
        for person in ("Zhao", "Sun")[:self.actions.show(1)["approvals_needed"]]:
            self.actions.approve(1, person)
        self.result = self.simulation.go_on()
        shown, = self.found()
        self.assertEqual(self.actions.show(1)["state"], "verified")
        self.assertEqual([(row["do"], row["target"]) for row in self.simulation.store.rows("SELECT * FROM simulation_operation")],
                         [(do, target)])
        return shown

    @slow
    def test_seeds(self):
        self.actions.set_mode("advice", "Li")
        self.own_scenario("fence-intrusion")
        for name in ("fence-intrusion", "fence-silent", "door-open", "access-slow", "terminal-lights-circuits",
                     "terminal-lights-schedule", "apoc-old-data", "apoc-three-problems"):
            for seed in (1, 2, 3):
                with self.subTest(name, seed=seed):
                    self.run_scenario(name, seed=seed)
                    self.found()

    def test_intrusion(self):
        self.own_scenario("fence-intrusion")
        self.run_scenario("fence-intrusion")
        shown, = self.found()
        self.assertEqual((shown["cause"], shown["cause_kind"], shown["priority"]), (SECTION, "reported", "P0"))
        self.assertEqual(self.reasons(), ["work_order.report_advice", "work_order.advice"])
        self.assertEqual(self.actions.alarms(1), [])  # it is no fire alarm, so it stops no actions
        self.assertEqual(self.problems(self.actions.approve, 1, "Zhao"), [("refused.only_people", {"id": SECTION})])
        self.assertIn("reports: intrusion alarm. Decide now", self.run_aco("work-order", "1")[1])
        self.assertIn("上报：入侵报警。请立即", self.run_aco("work-order", "1", "--lang", "zh-CN")[1])
        self.assertIn("with the tower", self.run_aco("incident", "1", "--view", "business")[1])

    def test_fence_not_watched(self):
        """Nobody knows whether somebody is there: unknown, not normal and not an intrusion."""
        self.run_scenario("fence-silent")
        shown, = self.found()
        self.assertEqual({item["resource"]: item["state"] for item in shown["affected"]},
                         {FENCE: "unknown", **{f"mec:fence-section:north-{number}": "unknown" for number in (1, 2, 3)}})
        self.assertIn("Send a patrol", self.actions.work_orders()[0]["steps"][0]["en"])

    def test_access(self):
        shown = self.recover("access-slow", "restore_setting", ACCESS)
        self.assertEqual({item["resource"].split(":")[1] for item in shown["affected"]}, {"application", "door-controller"})
        self.run_scenario("door-open")
        shown, = self.found()
        self.assertEqual((shown["cause"], shown["cause_kind"]), (DOOR, "reported"))
        self.assertEqual(self.reasons(), ["work_order.advice"])

    def test_lighting(self):
        shown = self.recover("terminal-lights-schedule", "restore_setting", BUILDING)
        self.assertEqual(sum(item["resource"].startswith("mec:lighting-controller:") for item in shown["affected"]), 3)
        self.run_scenario("terminal-lights-schedule")  # when a person is asked, every dark area is known
        self.assertEqual((self.result["state"], len(self.incidents.show(2)["alerts"])), ("waiting", 4))
        self.simulation.go_on()
        self.run_scenario("terminal-lights-circuits")
        shown, = self.found()
        self.assertEqual((shown["cause"], shown["cause_kind"]), (HALLS, "failed"))

    def test_old_data(self):
        shown = self.recover("apoc-old-data", "restart", OVERVIEW)
        self.assertEqual(shown["cause"], OVERVIEW)

    def test_three_problems(self):
        """Each has its own incident, and the priorities say with which to begin."""
        self.run_scenario("apoc-three-problems")
        self.assertEqual({(item["cause"], item["priority"]) for item in self.found()},
                         {(RUNWAY, "P0"), (DOOR, "P1"), (HALLS, "P2")})
