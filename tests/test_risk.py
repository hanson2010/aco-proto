import unittest

from aco.actions.risk import approvals, evaluate
from aco.pkg import times

from .test_actions import DATABASE, LIGHTS, Recovery

BOTH = {"apt:service:a": "P0", "apt:service:b": "P1"}


def level(services, load, failing=(), target="P1", confirmed=False, **changes):
    content = {"interrupts": True, "undo": "x", "score": 1, **changes}
    return evaluate(content, [{"criticality": target}], services, set(failing), load, confirmed)["level"]


def periods(*loads):
    return [{"from_minute": minute, "load": load} for minute, load in loads]


class Table(unittest.TestCase):
    def test_every_cell(self):
        for services, expected in (({}, ["low"] * 4), ({"s": "P3"}, ["low"] * 4),
                                   ({"s": "P2"}, ["low", "low", "medium", "medium"]),
                                   ({"s": "P1"}, ["low", "medium", "medium", "medium"]),
                                   ({"s": "P0"}, ["medium", "medium", "high", "high"])):
            self.assertEqual([level(services, load) for load in ("low", "normal", "peak", "unknown")], expected, services)

    def test_failing_services_cannot_be_interrupted(self):
        self.assertEqual(level(BOTH, "peak"), "high")
        self.assertEqual(level(BOTH, "peak", failing=["apt:service:a"]), "medium")
        self.assertEqual(level(BOTH, "peak", failing=BOTH), "low")
        self.assertEqual(level(BOTH, "peak", interrupts=False), "low")

    def test_two_unfavourable_factors_raise(self):
        self.assertEqual(level({}, "low", target="P0"), "low")
        self.assertEqual(level({}, "low", target="P0", undo=None), "medium")
        self.assertEqual(level({}, "low", target="P0", score=0.9), "medium")
        self.assertEqual(level({}, "low", target="P0", score=0.9, confirmed=True), "low")
        self.assertEqual(level(BOTH, "peak", target="P0", undo=None), "high")

    def test_approvals(self):
        self.assertEqual([[approvals(tier, risk) for risk in ("low", "medium", "high")] for tier in ("T1", "T2", "T3")],
                         [[0, 1, 2], [1, 1, 2], [0, 0, 0]])


class Decisions(Recovery):
    def restart(self, *loads):
        """A hanging service is restarted. The load decides about the risk."""
        self.runbook()
        name = self.hung(flight_load=periods(*loads))
        self.again()
        return name

    def working(self, *loads):
        """The configuration fault, but the flight displays still count as working."""
        self.change_file("targets", lambda content: content.update(services={}))
        self.again()
        return self.scenario(flight_load=periods(*loads))

    def load_from_now_on(self, load):
        """The flight load changes after the decision, before the run goes on."""
        now = self.signals.run(1)["now"]
        self.signals.store.db.execute("DELETE FROM signals_flight_load")
        self.signals.set_flight_load(1, [(now, None, load)])

    def test_configuration_fault(self):
        self.start()
        found = self.actions.show(1)
        factors, waiting = found["risk"]["factors"], found["risk"]["waiting"]
        self.assertEqual((found["risk"]["level"], found["approvals_needed"]), ("medium", 1))
        self.assertEqual((factors["interrupts"], factors["load"], factors["criticality"]),
                         (["apt:service:announcements"], "normal", "P0"))
        self.assertIn("apt:service:flight-displays-east", waiting["failing"])
        self.assertIsNotNone(waiting["remaining"])
        self.assertIsNone(waiting["later"])
        self.assertEqual(self.refused(self.actions.approve, 1, "Qian"), "refused.role")
        self.assertEqual(self.actions.approve(1, "Zhao"), 0)

    def test_unknown_load_is_a_peak(self):
        self.start(self.scenario(flight_load=[]))
        self.assertEqual(self.actions.show(1)["risk"]["factors"]["load"], "unknown")

    def test_restart_outside_and_during_the_peak(self):
        self.assertEqual(self.start(self.restart((0, "low")))["state"], "finished")
        self.assertEqual((self.actions.show(1)["risk"]["level"], self.actions.show(1)["state"]), ("low", "verified"))
        self.assertEqual(self.start(self.restart((0, "peak")))["state"], "waiting")
        self.assertEqual((self.actions.show(2)["risk"]["level"], self.actions.show(2)["tier"]), ("medium", "T1"))
        self.actions.approve(2, "Sun")
        self.simulation.go_on()
        self.assertEqual(self.actions.show(2)["state"], "verified")

    def test_two_approvals(self):
        self.start(self.working((0, "peak")))
        self.assertEqual((self.actions.show(1)["risk"]["level"], self.actions.show(1)["approvals_needed"]), ("high", 2))
        self.assertEqual(self.actions.approve(1, "Zhao"), 1)
        self.assertEqual(self.actions.show(1)["state"], "approved_once")
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.same_admin")
        self.simulation.go_on(minutes=1)
        self.assertNotIn("started", self.kinds())
        self.assertEqual(self.actions.approve(1, "Sun"), 0)
        self.simulation.go_on()
        self.assertEqual((self.actions.show(1)["state"], self.actions.show(1)["approvals"]), ("verified", ["Zhao", "Sun"]))

    def test_only_one_approval(self):
        self.start(self.working((0, "peak")))
        before = self.run_aco("action", "1")[1]
        for name in ("Zhao", "Sun", "Wang"):
            self.graph_area.people.set_role(name, "engineer", "Li")
        self.assertNotEqual(self.run_aco("action", "1")[1], before)  # it says that there are too few who may approve
        self.actions.approve(1, "Li")
        while self.simulation.runs()[-1]["state"] == "waiting":
            self.simulation.go_on()
        self.assertEqual(self.actions.show(1)["state"], "expired")
        self.assertNotIn("started", self.kinds())
        self.assertEqual(self.reasons(), ["work_order.undecided"])

    def test_peak_begins_after_the_approval(self):
        self.start(self.working((0, "normal")))
        self.assertEqual(self.actions.show(1)["risk"]["level"], "medium")
        self.actions.approve(1, "Zhao")
        self.load_from_now_on("peak")
        self.assertEqual(self.simulation.go_on()["state"], "waiting")
        found = self.actions.show(1)
        self.assertEqual((found["state"], found["risk"]["level"], found["approvals"], found["approvals_needed"]),
                         ("risk_risen", "high", [], 2))
        self.assertEqual([self.actions.approve(1, name) for name in ("Zhao", "Sun")], [1, 0])
        self.simulation.go_on()
        self.assertEqual(self.actions.show(1)["state"], "verified")

    def test_restart_needs_approval_when_the_peak_has_begun(self):
        self.start(self.restart((0, "peak")))
        self.load_from_now_on("low")
        self.actions.approve(1, "Zhao")
        self.load_from_now_on("peak")
        self.assertEqual(self.simulation.go_on()["state"], "waiting")
        found = self.actions.show(1)
        self.assertEqual((found["state"], found["risk"]["level"], found["approvals_needed"]), ("risk_risen", "medium", 1))

    def test_restart_runs_itself_when_the_peak_is_over(self):
        self.start(self.restart((0, "peak"), (13, "low")))
        self.assertEqual(self.actions.show(1)["approvals_needed"], 1)
        self.simulation.go_on()
        self.assertEqual((self.actions.show(1)["state"], self.actions.show(1)["approvals"]), ("verified", []))

    def test_risk_falls_after_the_approval(self):
        self.start(self.working((0, "peak")))
        self.actions.approve(1, "Zhao")
        self.actions.approve(1, "Sun")
        self.load_from_now_on("low")
        self.simulation.go_on()
        self.assertEqual(self.actions.show(1)["state"], "verified")

    def test_better_to_wait(self):
        self.start(self.working((0, "peak"), (20, "peak"), (40, "low")))
        waiting = self.actions.show(1)["risk"]["waiting"]
        self.assertEqual(waiting, {"failing": [], "remaining": None, "later": "2026-12-12T00:40:00Z", "load": "low"})
        self.start(self.working((0, "peak")))
        self.assertIsNone(self.actions.show(2)["risk"]["waiting"]["later"])

    def test_safety_critical_target_stays_advice(self):
        self.runbook(interrupts=False)
        name = self.equipment(LIGHTS)
        self.again()
        self.start(name)
        found = self.actions.show(1)
        self.assertEqual((found["tier"], found["state"], found["approvals_needed"]), ("T3", "advised", 0))

    def test_faulty_scenario_fields(self):
        for loads in ([{"from_minute": 0, "load": "busy"}], periods((5, "low"), (1, "low"))):
            (_, values), = self.problems(self.simulation.run, self.scenario(flight_load=loads))
            self.assertEqual(values["item"], "flight_load")
        for before in ({DATABASE: 1}, {"apt:service:flight-displays-east": -1}):
            (_, values), = self.problems(self.simulation.run, self.scenario(used_before=before))
            self.assertEqual(values["item"], "used_before")

    def test_flight_load_of_a_run(self):
        self.start(self.scenario(flight_load=periods((0, "low"), (10, "peak"))))
        start = int(times.parse("2026-12-12T00:00:00Z").timestamp())
        self.assertEqual([self.signals.flight_load(1, start + second) for second in (-1, 0, 599, 600, 9999)],
                         ["unknown", "low", "low", "peak", "peak"])
        self.assertEqual(self.signals.later_loads(1, start), [(start + 600, "peak")])


class Requests(Recovery):
    def setUp(self):
        super().setUp()
        self.runbook("restart-database", tier="T2", when={"types": ["database"]})
        self.change_file("faults/connection-leak", lambda content: content["ended_by"].append("restart"))
        self.again()
        self.start()

    def test_runbook_that_fits(self):
        first = self.actions.show(1)["runbook"]
        other = "restart-database" if first == "undo-configuration" else "undo-configuration"
        self.actions.request(1, other, "Zhao")
        self.assertEqual(self.simulation.go_on()["state"], "waiting")
        self.assertEqual([(item["runbook"], item["state"]) for item in self.actions.list()][0], (first, "outdated"))
        self.assertEqual(self.actions.show(2)["runbook"], other)

    def test_runbooks_that_are_refused(self):
        for name, key in (("add-capacity", "refused.runbook_unfit"), ("none", "refused.runbook_unfit"),
                          (self.actions.show(1)["runbook"], "refused.runbook_tried")):
            self.assertEqual(self.refused(self.actions.request, 1, name, "Zhao"), key)
        self.actions.reject(1, "x", "Zhao")
        while self.simulation.runs()[-1]["state"] == "waiting":
            self.simulation.go_on()
        self.assertEqual(self.refused(self.actions.request, 1, "restart-database", "Zhao"), "refused.run_ended")


class WholeChain(Recovery):
    def test_from_message_to_review(self):
        """The same commands as people would type: a duty manager, an engineer, a supervisor and an admin."""
        def aco(person, *arguments):
            return self.run_aco(*arguments, "--by", person)[0]

        self.close_all()
        self.assertEqual([aco(name, "run", "configuration-fault") for name in ("Chen", "Zhao")], [1, 0])
        self.assertIn("P0", self.run_aco("messages", "--by", "Zhao")[1])
        self.assertEqual([aco(name, "take", "1") for name in ("Chen", "Zhao", "Li")], [1, 0, 1])
        self.assertEqual([aco(name, "approve", "1") for name in ("Chen", "Qian", "Zhao")], [1, 1, 0])
        self.assertEqual([aco(name, "continue") for name in ("Chen", "Qian")], [1, 0])
        self.assertEqual([aco(name, "review", "1") for name in ("Nobody", "Chen")], [1, 0])
        self.assertEqual([aco(name, "accept", "1") for name in ("Qian", "Zhao")], [1, 0])
        self.assertEqual([aco(name, "follow-up", "1", "--done") for name in ("Chen", "Qian")], [1, 0])
        self.open()
        self.assertEqual(self.actions.show(1)["state"], "verified")
        self.assertEqual(self.incidents.show(1)["taken_by"], "Zhao")
        self.assertEqual(len(self.graph_area.people.refusals()), 8)
