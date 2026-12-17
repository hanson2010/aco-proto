"""Cooling: the model, proposals for the water temperature, their results, and a chiller that wears."""
from unittest import mock

from aco.pkg import times
from aco.signals.cooling import Model

from .support import DAY, NOW, Airport, resource, slow

EAST, CONTROLLER, CHILLER = "apt:area:east-pier", "mec:controller:cooling", "mec:chiller:ch-1"
PANEL, COUNTER = "mec:fire-panel:east", "it:people-counter:east-pier"
VALUES = {"areas": {EAST: {"cooling_kw": 1800, "base_kw": 400, "outside_kw_per_k": 100}}, "per_person_kw": 0.2,
          "setpoint_c": 24, "cop": 5, "cop_per_water_k": 0.04, "cop_per_outside_k": 0.01, "part_loss": 0.4,
          "cooling_per_water_k": 0.02, "least_flow": 0.2, "humidity": {"base": 50, "per_water_k": 2, "per_outside_k": 0.5, "full_area": 10},
          "co2": {"outside": 400, "full_area": 500}}


class ByHand(Airport):
    def test_model(self):
        """28 °C outside, 1,000 of 2,000 people: 400 + 200 + 4 x 100 = 1,000 kW of cooling."""
        model, places = Model(VALUES), {EAST: {"limit": 2000, "fan_kw": 80}}
        found = model.plant(places, {EAST: 1000}, 28, 7, [1000, 1000])
        area = found["areas"][EAST]
        self.assertEqual((found["cooling_kw"], found["chillers"], found["part"], area["temperature"]), (1000, 1, 1, 24))
        self.assertAlmostEqual(area["flow"], 1000 / 1800)
        self.assertAlmostEqual(found["fan_kw"], 80 * (1000 / 1800) ** 3)
        self.assertAlmostEqual(found["chiller_kw"], 1000 / (5 * 1.02 * 0.975))
        self.assertEqual((area["humidity"], area["co2"]), (50 - 1 + 5, 650))
        warmer = model.plant(places, {EAST: 1000}, 28, 12, [1000, 1000])
        self.assertAlmostEqual(warmer["areas"][EAST]["flow"], 1000 / 1300)
        self.assertAlmostEqual(warmer["part"], 1000 / 1100)
        self.assertEqual(warmer["areas"][EAST]["humidity"], 64)
        hot = model.area(EAST, 1000, 2000, 38, 12)  # its air cannot bring 2,000 kW
        self.assertEqual(hot["flow"], 1)
        self.assertAlmostEqual(hot["temperature"], (600 + 3800 + 1100) / 200)

    def test_weather_water_and_load_are_removed(self):
        self.open()
        cooling, number = self.signals.cooling, self.signals.start_run(NOW)
        for outside, water, part, worse in ((20, 12, 0.4, 1), (37, 7, 1, 1), (37, 7, 1, 1.1)):
            power = part * cooling.model.capacity(3500, water)
            values = {("electric_power", CHILLER): worse * power * cooling.model.energy_per_cooling(part, water, outside),
                      ("cooling_power", CHILLER): power, ("water_temperature", CHILLER): water,
                      ("outside_temperature", CONTROLLER): outside}
            events = [{"kind": "metric", "quality": "good", "resource": target, "metric": metric, "at": times.text(NOW),
                       "value": value} for (metric, target), value in values.items()]
            (chiller, at, value), = cooling.corrected(number, events)
            self.assertEqual((chiller, at), (CHILLER, NOW))
            self.assertAlmostEqual(value, worse * 1000 / 5.6)

    def test_wrong_files_are_refused(self):
        self.open()
        folder = self.files([resource("mec:chiller:new", location="apt:room:energy-center", fields={
            "model": "A", "cooling_kw": 1, "lowest_water_temp_c": 12, "highest_water_temp_c": 5})])
        self.assertIn(("refused.bad_value", {"id": "mec:chiller:new", "field": "highest_water_temp_c"}),
                      self.problems(self.graph_area.load, folder, "more", "Li"))
        for changes in ({"weather": {"mean": "hot", "swing": 1}}, {"water_setting": "cold"}, {"doors": [{"area": "apt:none"}]}):
            self.scenario("cooling-day", **changes)
            self.assertIn(next(iter(changes)), str(self.problems(self.simulation.run, "changed")))
        self.close_all()
        self.change_file("cooling", lambda content: content.update(interval_minutes=5, least_saving=2))
        self.assertEqual([values["item"] for _, values in self.problems(self.open)], ["interval_minutes", "least_saving"])


class Advice(Airport):
    """A quiet night with a setting of 7 °C."""

    def night(self, minutes=62, mode="act", **changes):
        """The early morning from 06:00, when the airport opens: in its closed hours nobody is in the areas, and comfort
        only counts where people are."""
        self.open()
        self.collection.load("Li")
        self.actions.set_mode(mode, "Li")
        self.result = self.simulation.run(self.scenario("cooling-day", minutes=minutes, start="2026-12-12T06:00:00+08:00", **changes))
        return self.result

    def proposals(self):
        return [self.actions.show(item["number"]) for item in sorted(self.actions.list(run=1), key=lambda item: item["number"])]

    def operations(self):
        return [row["do"] for row in self.simulation.store.db.execute("SELECT do FROM simulation_operation ORDER BY number")]

    def view(self):
        return self.actions.cooling.view(1)

    def test_approved(self):
        self.assertEqual(self.night(minutes=125)["state"], "waiting")
        shown, = self.proposals()
        self.assertEqual((shown["tier"], shown["incident"], shown["approvals_needed"], shown["risk"]["level"]), ("T2", None, 1, "low"))
        setting = shown["setting"]
        self.assertEqual((setting["from"], setting["to"], setting["purpose"], len(setting["areas"])), (7, 12, "saving", 3))
        self.assertGreater(setting["saving"], 0.03)
        self.assertEqual(self.operations(), [])
        self.actions.approve(1, "Li")
        self.assertEqual(self.simulation.go_on()["state"], "finished")
        shown, = self.proposals()
        self.assertEqual((shown["state"], self.operations()), ("verified", ["set_water_temperature=12"]))
        self.assertEqual(self.view()["setting"], 12)
        result, = self.actions.cooling.results(1)
        result = result["result"]
        self.assertEqual((result["comfort"], result["clear"]), (1, True))
        for command in (("cooling",), ("cooling", "--results"), ("actions",), ("action", "1")):
            for language in ("en", "zh-CN"):
                code, out, error = self.run_aco(*command, "--lang", language)
                self.assertEqual((code, error), (0, ""))
                self.assertIn("12", out)
                self.assertNotIn("{{", out)
        self.assertIn("100% of the readings", self.run_aco("cooling", "--results")[1])

    @slow
    def test_nobody_approves(self):
        self.night(minutes=125)
        self.simulation.go_on()  # without a decision
        self.simulation.go_on()
        self.assertEqual([item["state"] for item in self.proposals()], ["expired", "expired"])
        self.assertEqual((self.actions.work_orders(run=1), self.operations(), self.view()["setting"]), ([], [], 7))

    @slow
    def test_mode_advice_only_shows(self):
        self.assertEqual(self.night(mode="advice")["state"], "finished")
        self.assertEqual((self.proposals(), self.view()["proposal"]["to"]), ([], 12))
        self.assertIn("in mode advice", self.run_aco("cooling")[1])

    @slow
    def test_a_setting_that_is_not_allowed(self):
        self.night(minutes=20)
        found = self.actions.cooling.best(1)[2]
        for wrong in (4, 13):
            self.assertFalse(self.actions.cooling.propose(1, {**found, "to": wrong}, self.signals.run(1)["now"]))
        for shown in self.proposals():
            self.assertEqual((shown["state"], shown["records"][-1]["reason"][0]), ("not_allowed", "refused.setting_range"))
            self.assertTrue(self.problems(self.actions.approve, shown["number"], "Li"))

    @slow
    def test_an_area_leaves_its_range(self):
        """The real humidity rises more than the model of ACO says."""
        self.change_file("cooling", lambda content: content["simulated"]["humidity"].update(per_water_k=5))
        self.night(minutes=125)
        self.actions.approve(1, "Li")
        self.simulation.go_on()
        shown = self.proposals()[0]
        self.assertEqual([item["kind"] for item in shown["records"]][-2:], ["check_failed", "undone"])
        self.assertEqual(shown["records"][-2]["result"]["metric"], "humidity")
        self.assertEqual(self.operations()[:2], ["set_water_temperature=12", "set_water_temperature=7"])
        self.assertIn("humidity", self.run_aco("cooling", "--results")[1])
        self.assertLess(max((item["setting"]["to"] for item in self.proposals()[1:]), default=7), 12)  # not tried again

    @slow
    def test_comfort_comes_first(self):
        """Water of 12 °C would save energy, but the air would become too humid; what is too humid already is corrected."""
        self.change_file("cooling", lambda content: content["comfort"].update(humidity=[40, 52]))
        self.night(minutes=20)
        self.assertLess(self.view()["proposal"]["to"] if self.view()["proposal"] else 7, 12)
        self.night(minutes=62, water_setting=12)
        shown = self.actions.show(self.result["actions"][0])
        self.assertEqual(shown["setting"]["purpose"], "comfort")
        self.assertLess(shown["setting"]["to"], 12)

    @slow
    def test_no_useful_change(self):
        self.assertEqual(self.night(water_setting=12)["state"], "finished")
        self.assertEqual((self.proposals(), self.view()["reason"]), ([], "no_saving"))

    @slow
    def test_old_data_and_open_incidents(self):
        self.night(silent=[{"resource": COUNTER, "at_minute": 5}])
        self.assertEqual((self.proposals(), self.view()["reason"]), ([], "old_data"))
        self.assertIn("not up to date", self.run_aco("cooling")[1])
        self.night(minutes=20)
        with mock.patch.object(self.actions.cooling, "_disturbed", return_value=True):
            self.assertEqual(self.actions.cooling.best(2)[1], "incident")
        with mock.patch.object(self.actions.cooling.incidents, "open", return_value=[{"number": 1}]):
            for target, ended, expected in ((CHILLER, None, True), (CHILLER, "x", False), ("it:database:fids-01", None, False),
                                            ("mec:circuit:chillers-1", None, True)):
                with mock.patch.object(self.actions.cooling.incidents, "show", return_value={"alerts": [{"resource": target, "ended": ended}]}):
                    self.assertEqual(self.actions.cooling._disturbed(2), expected)

    @slow
    def test_doors_are_left_to_the_controllers(self):
        self.night(minutes=58, doors=[{"area": EAST, "at_minute": 20, "minutes": 20, "more_kw": 200, "warmer_k": 4}])
        start = self.signals.run(1)["started"]
        at = lambda minute: self.signals.cooling.state(1, start + minute * 60)["areas"][EAST]["temperature"]
        self.assertGreater(at(20), 27)
        self.assertLess(at(36), 25)
        self.assertEqual((self.proposals(), self.operations()), ([], []))

    @slow
    def test_fire_alarm(self):
        self.change_file("scenarios/cooling-day", lambda content: content["senders"].append(PANEL))
        self.night(minutes=70, faults=[{"fault": "fire-alarm", "target": PANEL, "at_minute": 63, "minutes": None}])
        self.assertEqual(self.proposals()[0]["state"], "rehearsed")
        self.simulation.go_on()
        self.assertEqual((self.proposals()[0]["state"], self.operations()), ("withdrawn", []))

    @slow
    def test_a_saving_within_the_error_is_not_claimed(self):
        self.night(minutes=20)
        self.actions.cooling.propose(1, self.actions.cooling.best(1)[2], NOW)
        proposal, began = self.actions.store.proposals(run=1)[0], NOW + DAY

        def result(used, later=100):
            """The model expects 100 kW; before the change 100 kW and then `later` were measured."""
            def explained(run, at, water=None):
                return 100, 100 if at < began - 7200 else later if at < began else used
            with mock.patch.object(self.actions.cooling.cooling, "explained", explained):
                return self.actions.cooling.result(proposal, began, began + 3600)
        self.assertEqual([result(90)[name] for name in ("used_kwh", "expected_kwh", "saving", "error", "clear")], [90, 100, 0.1, 0, True])
        self.assertEqual([result(97, 105)[name] for name in ("saving", "error", "clear")], [0.03, 0.05, False])


class Wear(Airport):
    @slow
    def test_worn_chiller(self):
        self.change_file("faults/chiller-fouling", lambda content: content["target"]["metrics"]["energy_share"]["rise"].update(per_s=3e-7))
        for name in ("chiller", "controller"):
            self.change_file(f"metrics/{name}", lambda content: [item.update(interval_s=300) for item in content.values()])
        for path in (self.catalogue / "points").glob("*.json"):
            self.change_file(f"points/{path.stem}", lambda content: [item.update(interval_s=300) for item in content["points"]
                                                                     if item["resource"].split(":")[1] in ("chiller", "controller")])
        self.open()
        self.collection.load("Li")
        self.incidents.load_failures("Li")
        incident = self.run_scenario(self.scenario("chiller-wear", minutes=5100, step_s=300))
        self.assertEqual((incident["cause"], incident["cause_kind"]), (CHILLER, "declining"))
        self.assertEqual(incident["failure"]["fits"][0]["failure"], "chiller-fouled")
        energy = incident["energy"]
        self.assertGreater(energy["itself"], 0)
        self.assertLessEqual(abs(energy["more"] - sum(energy[name] for name in ("itself", "people", "weather", "rest"))), 2)
        self.assertIn("From the chiller itself", self.run_aco("incident", "1", "--view", "technical")[1])
        self.assertEqual(len(self.incidents.list(1)), 1)
