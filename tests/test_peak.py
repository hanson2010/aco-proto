"""A flight peak across both domains: power near its limit, linked findings, and a fault hidden in the peak."""
from unittest import mock

from aco.pkg import times

from .support import HOUR, NOW, Airport, slow
from .test_actions import Recovery

CIRCUIT, OTHER, PIER = "mec:circuit:chillers-1", "mec:circuit:chillers-2", "apt:area:east-pier"
CORE, DATABASE = "it:application:fids-core", "it:database:fids-01"
NOON = NOW + 12 * HOUR


class Power(Airport):
    def test_share_by_hand(self):
        """2,500 A at 400 V and a power factor of 0.9 are 1,559 kW. Each chiller has a pump of 90 kW and a tower of 45 kW."""
        self.open()
        cooling = self.signals.cooling
        self.assertEqual(round(cooling.limit_kw(CIRCUIT)), 1559)
        self.assertEqual(cooling.circuits, {CIRCUIT: {"mec:chiller:ch-1": 135, "mec:chiller:ch-2": 135}, OTHER: {"mec:chiller:ch-3": 135}})
        running = {"mec:chiller:ch-1": 500, "mec:chiller:ch-2": 450, "mec:chiller:ch-3": 400}
        self.assertAlmostEqual(cooling.share(CIRCUIT, running), 100 * 1220 / 1558.8, places=1)
        self.assertAlmostEqual(cooling.share(OTHER, running), 100 * 535 / 1558.8, places=1)

    def hot(self, mean=30, **changes):
        """The cooling plant alone on a hot day."""
        content = self.simulation.files.scenario("flight-peak")
        senders = [item for item in content["senders"] if item.split(":")[1] in (
            "chiller", "air-handler", "circuit", "people-counter") or item == "mec:controller:cooling"]
        return self.simulation.run(self.scenario("flight-peak", **{
            "senders": senders, "traces": [], "faults": [], "step_s": 60, "weather": {"mean": mean, "swing": 4},
            "expected": {"incidents": 0}, **changes}))["run"]

    def test_advice_before_the_limit(self):
        self.open()
        run = self.hot()
        self.assertEqual(self.incidents.list(run), [])
        advice, = self.incidents.supplies.list(run)
        self.assertEqual((advice["resource"], {item["resource"] for item in advice["loads"]}),
                         (CIRCUIT, {"mec:chiller:ch-1", "mec:chiller:ch-2"}))
        self.assertTrue(95 < advice["highest"] < 100)
        self.assertEqual(sorted(advice["loads"], key=lambda item: -item["kw"]), advice["loads"])
        for person, count in (("Li", 1), ("Zhao", 1), ("Chen", 0)):
            found = [item for item in self.graph_area.people.messages(person) if item["text"][0] == "message.supply"]
            self.assertEqual(len(found), count)
        for language, words in (("en", "Start chiller 3"), ("zh-CN", "启动另一回路的 3 号冷水机组")):
            self.assertIn("1,559 kW", self.run_aco("supplies", "--lang", language)[1])
            if advice["until"] is None:
                self.assertIn(words, self.run_aco("supplies", "--lang", language)[1])
        with mock.patch.dict(self.signals.resources["mec:chiller:ch-1"], safety_critical=True):
            self.assertEqual([item for item, _ in self.signals.cooling.consumers(run, CIRCUIT)], ["mec:chiller:ch-2"])
        with mock.patch.object(self.signals.passengers, "expected_people", return_value=None):  # old flight data
            found = self.incidents.supplies.show(run)[0]
            self.assertIsNotNone(found["present"])
            self.assertIsNone(found["highest"])

    def test_beyond_the_limit(self):
        self.open()
        run = self.hot(mean=32)
        incident, = self.incidents.list(run)
        advice, = self.incidents.supplies.list(run)  # warned before the reading passed 95%, and so before the limit
        first = next(item.at for item in self.signals.readings(run, CIRCUIT, "load_share", 0, 2**62) if item.value > 95)
        self.assertLess(advice["since"], times.text(first))
        self.assertLess(advice["since"], incident["opened"])
        self.assertEqual((incident["cause"], incident["cause_kind"]), (CIRCUIT, "overloaded"))
        self.assertEqual(self.actions.list(incident=incident["number"]), [])  # a safety-critical resource: people act
        self.assertTrue(self.actions.work_orders(incident=incident["number"]))

    def test_wrong_files(self):
        for changes, item in (({"warn_share": 101}, "warn_share"), ({"calm_minutes": -1}, "calm_minutes"),
                              ({"measures": {}}, "measures"), ({"source": 1}, "source")):
            kept = (self.catalogue / "supplies.json").read_bytes()
            self.change_file("supplies", lambda content: content.update(changes))
            self.assertEqual([values["item"] for _, values in self.problems(self.open)], [item])
            (self.catalogue / "supplies.json").write_bytes(kept)

    def test_run_without_circuits(self):
        self.open()
        self.simulation.run("configuration-fault")
        self.assertEqual((self.incidents.supplies.show(1), self.incidents.peaks(1)), ([], []))
        self.assertIn("no readings of a power circuit", self.run_aco("supplies")[1])


class Peak(Recovery):
    @slow
    def test_linked(self):
        run = self.start("flight-peak-unrelated")["run"]
        self.assertTrue(self.result["score"]["right"], self.result["score"])
        self.assertEqual(self.incidents.peaks(run), [
            {"since": times.text(NOON + HOUR), "incidents": [1], "areas": [PIER], "circuits": [CIRCUIT]}])
        shown = self.incidents.show(1)
        self.assertEqual((shown["cause"], shown["cause_kind"], shown["trigger"]["state"]), (CORE, "overloaded", "none"))
        self.assertEqual({item["runbook"] for item in self.actions.list(run=run)}, {"add-capacity"})  # no undo, no restart
        airport, technical = (self.run_aco("incident", "1", "--view", view)[1] for view in ("business", "technical"))
        self.assertIn("Have a technician stand by in the east pier", airport)
        self.assertNotIn("Start chiller 3", airport)
        self.assertIn("Start chiller 3", technical)
        self.assertIn("No change was recorded", technical)
        self.assertIn("Flight peak since", self.run_aco("incidents")[1])

    def test_fault_hidden_in_the_peak(self):
        run = self.start("flight-peak-change")["run"]
        first, second = (self.incidents.show(number) for number in (1, 2))
        self.assertEqual((first["cause"], first["cause_kind"], first["trigger"]["state"]), (CORE, "overloaded", "none"))
        self.assertEqual((second["cause"], second["cause_kind"], second["beside"]), (DATABASE, "degraded", 1))
        self.assertEqual(second["trigger"]["change"]["resource"], DATABASE)
        self.assertTrue(any(item.get("demand") for item in second["candidates"][0]["evidence"]))
        self.assertIn("High demand", self.run_aco("incident", "2")[1])
        self.assertIn("Separated from incident 1", self.run_aco("incident", "2")[1])
        self.assertEqual(self.incidents.peaks(run)[0]["incidents"], [1])
        for number in self.result["actions"]:
            self.actions.approve(number, "Li")
            if self.actions.show(number)["state"] == "approved_once":
                self.actions.approve(number, "Wang")
        self.result = self.simulation.go_on()
        self.assertTrue(self.result["score"]["right"], self.result["score"])
        self.assertIn(("undo-configuration", "verified"), [(item["runbook"], item["state"]) for item in self.actions.list(run=run)])

    def both(self, peak, fault=10, change=8):
        """Overload and faulty change in the short scenario, in any order."""
        content = self.simulation.files.scenario("load-peak")
        base = {"fault": "flight-peak", "target": CORE, "minutes": 12, "at_minute": peak}
        leak = {"fault": "connection-leak", "target": DATABASE, "at_minute": fault, "minutes": 10}
        record = {"at_minute": change, "resource": DATABASE, "text": "变更", "setting": "a", "before": "1", "after": "2"}
        return self.start(self.scenario("load-peak", faults=[base, leak], changes=[record], traces=content["traces"]))

    def test_peak_and_fault_together(self):
        for peak in (10, 13):
            self.both(peak)
            shown, = [self.incidents.show(item["number"]) for item in self.incidents.list(self.result["run"])]
            self.assertEqual((shown["cause"], shown["cause_kind"]), (DATABASE, "degraded"))
            self.assertEqual([item["runbook"] for item in self.actions.list(run=self.result["run"])], ["undo-configuration"])

    def test_without_a_change_one_incident(self):
        """The same signs without a change of the database stay in one incident."""
        self.both(5, change=0)
        self.assertEqual(len(self.incidents.list(self.result["run"])), 1)

    def test_a_failure_is_not_linked(self):
        load = [{"from_minute": 0, "load": "peak"}]
        run = self.start(self.hung(flight_load=load))["run"]
        self.assertNotEqual(self.incidents.list(run)[0]["cause_kind"], "overloaded")
        self.assertEqual(self.incidents.peaks(run), [])
