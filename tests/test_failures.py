"""Descriptions of failures, signs, matching, findings on site and what ACO learns from them."""
import json
import sqlite3

from aco.incidents.failures import compare

from .support import BELT, DAY, HOUR, NOW, Airport, BeltReadings, write_json, slow
from .test_upgrade import BEFORE_FAILURES

BEARING, LOOSE, JAM = "drive-bearing-worn", "belt-loose", "object-jammed"
CHAIN = "drive-chain-worn"


class Files(Airport):
    def wrong(self, file=BEARING, **changes):
        """What is refused after these changes. None removes a field."""
        path = self.catalogue / f"failures/{file}.json"
        original = path.read_bytes()
        content = {**json.loads(original), **changes}
        write_json(path, {key: value for key, value in content.items() if value is not None})
        found = [(values["file"], values["item"]) for _, values in self.problems(self.incidents.load_failures, "Li")]
        path.write_bytes(original)
        self.assertEqual({name for name, _ in found}, {f"{file}.json"})
        return [item for _, item in found]

    def test_wrong_files(self):
        self.open()
        for field in ("name", "part", "function", "failure", "mechanism", "source", "signs", "types", "steps"):
            self.assertEqual(self.wrong(**{field: None}), [field])
        slow = {"metric": "vibration", "shows": "slowly"}
        for changes, item in (
                ({"signs": []}, "signs"), ({"signs": [slow]}, "signs"), ({"signs": ["x"]}, "signs.1"),
                ({"signs": [{**slow, "required": True}, slow]}, "signs"),
                ({"signs": [{**slow, "metric": "none"}]}, "signs.1"), ({"signs": [{**slow, "shows": "outside"}]}, "signs.1"),
                ({"signs": [{**slow, "metric": "speed"}]}, "signs.1"), ({"signs": [{**slow, "required": 1}]}, "signs.1"),
                ({"unlike": [{"failure": "none", "metric": "belt_tension"}]}, "unlike.1"),
                ({"unlike": [{"failure": BEARING, "metric": "belt_tension"}]}, "unlike.1"),
                ({"unlike": [{"failure": LOOSE, "metric": "x"}]}, "unlike.1"), ({"unlike": {}}, "unlike"),
                ({"checks": {"vibration": "x"}}, "checks.belt_tension"), ({"checks": []}, "checks"),
                ({"types": ["nothing"]}, "types"), ({"types": []}, "types"), ({"more": 1}, "more"), ({"steps": []}, "steps")):
            self.assertEqual(self.wrong(**changes), [item], changes)
        write_json(self.catalogue / "failures/none.json", {})
        self.assertIn(("refused.bad_type_file", {"file": "none.json", "item": "none"}),
                      [tuple(item) for item in self.problems(self.incidents.load_failures, "Li")])
        self.assertEqual(self.incidents.failures(), [])

    def test_versions(self):
        self.open()
        self.assertEqual(self.problems(self.incidents.load_failures, "Chen")[0][0], "refused.role")
        self.assertEqual(self.incidents.load_failures("Li")["new"], [LOOSE, "chiller-fouled", BEARING, CHAIN, JAM])
        self.assertEqual(self.incidents.load_failures("Li")["unchanged"], [LOOSE, "chiller-fouled", BEARING, CHAIN, JAM])
        self.change_file(f"failures/{JAM}", lambda content: content.update(part="皮带"))
        self.change_file(f"failures/{LOOSE}", lambda content: content.pop("source"))
        self.problems(self.incidents.load_failures, "Li")
        self.assertEqual({item["version"] for item in self.incidents.failures()}, {1})  # nothing was changed
        for name in (LOOSE, BEARING, CHAIN):
            (self.catalogue / f"failures/{name}.json").unlink()
        self.assertEqual(self.incidents.load_failures("Li"),
                         {"new": [], "changed": [JAM], "unchanged": ["chiller-fouled"], "removed": [LOOSE, BEARING, CHAIN]})
        self.assertEqual([item["version"] for item in self.incidents.failure(JAM)["versions"]], [1, 2])
        self.assertFalse(self.incidents.failure(LOOSE)["in_use"])
        self.assertEqual(self.problems(self.incidents.failure, "x")[0][0], "refused.unknown_failure")
        for name in (JAM, "chiller-fouled"):
            (self.catalogue / f"failures/{name}.json").unlink()
        self.assertEqual(self.problems(self.incidents.load_failures, "Li")[0][0], "refused.no_files")

    def test_commands(self):
        self.assertIn("aco load-failures", self.run_aco("failures")[1])
        self.assertIn(f"New: {LOOSE}", self.run_aco("load-failures", "--by", "Li")[1])
        self.assertIn(f"Worn drive bearing ({BEARING}), version 1", self.run_aco("failures")[1])
        shown = self.run_aco("failures", LOOSE)[1]
        self.assertIn("Required sign: belt tension falls slowly", shown)
        self.assertIn("not yet checked by maintenance staff", shown)
        self.assertEqual(json.loads(self.run_aco("failures", LOOSE, "--json")[1])["failure"], LOOSE)


class Signs(BeltReadings):
    def setUp(self):
        super().setUp()
        self.write(NOW - 7 * DAY, NOW)

        self.written, self.factors = NOW, {}

    def sign(self, name, now):
        """What the metric shows when all readings until this time have arrived."""
        self.write(self.written, now + 1, **self.factors)
        self.written = max(self.written, now + 300)
        return self.incidents.knowledge.signs.of(self.number, BELT, name, now + 1)["state"]

    def test_slow_jump_and_normal(self):
        share = lambda at: max(0, at - NOW) / DAY  # noqa: E731
        self.factors = {"vibration": lambda at: 1 + 0.1 * share(at), "belt_tension": lambda at: 1 - 0.05 * share(at),
                        "motor_current": lambda at: 1.3 if share(at) > 4.5 else 1}
        self.assertEqual(self.sign("vibration", NOW + HOUR), "normal")
        for day in (2, 3, 4):  # advanced wear is never taken for a jump
            self.assertEqual(self.sign("vibration", NOW + day * DAY), "slowly")
        jump = NOW + 4 * DAY + DAY // 2
        self.assertEqual(self.sign("motor_current", jump), "normal")
        self.assertEqual(self.sign("motor_current", jump + 1500), "suddenly")
        for name in ("vibration", "belt_tension"):
            self.assertEqual(self.sign(name, NOW + 5 * DAY - 300), "slowly")
        self.assertEqual(self.sign("temperature", NOW + 5 * DAY - 300), "normal")

    def test_metric_without_wear(self):
        self.factors = {"speed": lambda at: 0.9 if at > NOW + DAY / 2 else 1}
        self.assertEqual(self.sign("speed", NOW + 6 * HOUR), "normal")
        self.assertEqual(self.sign("speed", NOW + 18 * HOUR), "outside")

    def test_missing(self):
        self.factors = {"leave_out": ("belt_tension",)}
        self.assertEqual(self.sign("vibration", NOW + HOUR), "normal")
        self.assertEqual(self.sign("belt_tension", NOW + HOUR), "missing")
        self.factors = {"quality": "bad"}
        self.assertEqual(self.sign("vibration", NOW + 2 * HOUR), "missing")


class Fit(Airport):
    """Matching, with states that the test chooses."""

    def setUp(self):
        super().setUp()
        self.open()
        self.incidents.load_failures("Li")
        self.known = {name: item for name, item in self.incidents.knowledge.used.items() if "conveyor" in item[1]["types"]}

    def compare(self, experience=lambda name, signs: (0, 0), **states):
        usual = dict.fromkeys(("vibration", "motor_current", "temperature", "belt_tension", "speed", "barrier_covered"),
                              "normal")
        fits, out = compare(self.known, {name: {"state": state, "value": 1, "normal": 1}
                                         for name, state in {**usual, **states}.items()}, experience)
        self.out = {item["failure"]: item for item in out}
        self.first = fits[0] if fits else None
        return [(item["failure"], item["fit"]) for item in fits]

    def test_normal_tension_rules_out_the_loose_belt(self):
        self.assertEqual(self.compare(vibration="slowly", motor_current="slowly"), [(BEARING, 0.75)])
        self.assertEqual([sign["metric"] for sign in self.out[LOOSE]["against"]], ["belt_tension", "speed"])

    def test_low_tension_speaks_against_the_bearing(self):
        self.assertEqual(self.compare(vibration="slowly", motor_current="slowly", belt_tension="slowly"), [(LOOSE, 0.75)])
        self.assertEqual(self.out[BEARING]["against"][-1]["unlike"], LOOSE)

    def test_jam(self):
        self.assertEqual(self.compare(motor_current="suddenly", vibration="suddenly", speed="outside", barrier_covered="outside"), [(JAM, 1.0)])
        self.assertEqual(self.compare(motor_current="suddenly", vibration="suddenly"), [(JAM, 0.6)])

    def test_nothing_fits(self):
        self.assertEqual(self.compare(), [])
        self.assertEqual(self.out, {})
        self.assertEqual(self.compare(vibration="slowly"), [])  # one sign alone is not enough

    def test_missing_evidence(self):
        self.assertEqual(self.compare(vibration="slowly", motor_current="slowly", belt_tension="missing"), [(BEARING, 0.75)])
        self.assertEqual(self.first["missing"], ["belt_tension"])
        found = self.compare(vibration="slowly", speed="outside", belt_tension="missing")
        self.assertEqual(found, [(LOOSE, 1.0)])

    def test_experience_changes_the_order_only(self):
        states = {"vibration": "slowly", "motor_current": "slowly", "speed": "outside", "belt_tension": "missing"}
        self.assertEqual([name for name, _ in self.compare(**states)], [LOOSE, BEARING])
        known = {LOOSE: (0, 3), BEARING: (3, 0)}
        found = self.compare(lambda name, signs: known.get(name, (0, 0)), **states)
        self.assertEqual(found, [(BEARING, 0.75), (LOOSE, 1.0)])
        self.assertEqual(self.compare(lambda name, signs: (9, 0), vibration="slowly"), [])


class Chain(BeltReadings):
    """From the readings to the finding on site."""

    def setUp(self):
        super().setUp()
        self.incidents.load_failures("Li")
        self.write(NOW - 7 * DAY, NOW)

    def wear(self, **more):
        share = lambda at: max(0, at - NOW) / DAY  # noqa: E731
        self.go(NOW, NOW + 4 * DAY, **{"vibration": lambda at: 1 + 0.1 * share(at),
                                       "motor_current": lambda at: 1 + 0.015 * share(at), **more})
        return self.order()

    def order(self, incident=1):
        return self.actions.store.add("work_order", run=self.number, incident=incident, steps="[]", resource=BELT,
                                      reason='["work_order.declining", {}]', team='"x"', created=NOW, due=NOW + 9 * DAY)

    def test_finding_is_needed_and_kept(self):
        order = self.wear()
        shown = self.actions.work_order(order)["failure"]
        self.assertEqual((shown["failure"], shown["checks"]), (BEARING, []))
        problem, = self.problems(self.actions.finish_order, order, "Done", "Zhao")
        self.assertEqual(problem[0], "refused.no_finding")
        self.assertIn(LOOSE, problem[1]["names"])
        self.assertEqual(self.problems(self.actions.finish_order, order, "x", "Zhao", found="x")[0][0], "refused.unknown_finding")
        self.assertEqual(self.actions.work_order(order)["state"], "open")
        self.actions.finish_order(order, "Done", "Zhao", "bearing", BEARING)
        finding = self.incidents.show(1)["finding"]
        self.assertEqual((finding["right"], finding["person"], finding["work_order"]), (True, "Zhao", order))
        self.assertIn("Found on site: Worn drive bearing", self.run_aco("work-order", str(order))[1])
        # The next work order of the incident needs no finding. A closed one keeps what it showed.
        second = self.order()
        self.change_file(f"failures/{BEARING}", lambda content: content.update(part="部件"))
        self.incidents.load_failures("Li")
        self.assertEqual(self.incidents.show(1)["failure"]["fits"][0]["version"], 1)
        self.assertEqual(self.incidents.show(1)["failure"]["fits"][0]["part"]["en"], "drive bearing")
        self.actions.finish_order(second, "Done", "Zhao")
        self.assertEqual(self.actions.work_order(order)["failure"]["version"], 1)
        before = self.incidents.knowledge.match(1)
        self.go(NOW + 4 * DAY, NOW + 4 * DAY + 2 * HOUR)
        self.assertEqual(self.incidents.knowledge.match(1), before)
        for language, text in (("en", "as suggested"), ("zh-CN", "与建议一致")):
            self.assertIn(text, self.run_aco("incident", "1", "--lang", language)[1])
        reported = self.actions.store.add("work_order", run=self.number, incident=None, steps="[]", resource=BELT,
                                          reason='["work_order.declining", {}]', team='"x"', created=NOW, due=NOW)
        self.assertEqual(self.problems(self.actions.finish_order, reported, "x", "Zhao", found="none")[0][0],
                         "refused.finding_without_incident")

    def test_only_changed_results_are_stored(self):
        self.wear()
        rows = self.incidents.store.rows("SELECT * FROM incidents_match")
        self.assertLess(len(rows), 10)
        self.assertEqual(rows[-1]["at"], NOW + 4 * DAY - HOUR)
        self.assertEqual(json.loads(rows[0]["content"])["fits"], [])  # the first sign alone fits nothing

    @slow
    def test_tension_not_measured(self):
        order = self.wear(leave_out=("belt_tension",))
        self.assertEqual(self.actions.work_order(order)["failure"]["checks"][0]["metric"], "belt_tension")
        self.assertIn("Missing evidence: Measure the belt tension", self.run_aco("work-order", str(order))[1])
        self.assertIn("unconfirmed because evidence is missing", self.run_aco("incident", "1")[1])

    def test_learning(self):
        order = self.wear()
        signs = ["vibration", "motor_current"]
        knowledge = self.incidents.knowledge

        def trusted(which):
            return knowledge._judged(knowledge._latest_findings(), BEARING, which)
        self.actions.finish_order(order, "Blocked", "Zhao", found=JAM)
        self.assertEqual(trusted(signs), (0, 1))
        self.assertEqual(trusted(["vibration"]), (0, 0))  # only for the same signs
        self.assertFalse(self.incidents.show(1)["finding"]["right"])
        # A corrected finding replaces the one before.
        self.actions.finish_order(self.order(), "Bearing after all", "Zhao", found=BEARING)
        self.assertEqual(trusted(signs), (1, 0))
        self.assertEqual(self.incidents.failure(BEARING)["right"], 1)

    def test_nothing_fits(self):
        self.go(NOW, NOW + HOUR, temperature=1.5)
        self.assertIn("The failure is unknown", self.run_aco("incident", "1")[1])
        self.actions.finish_order(self.order(), "x", "Zhao")  # no finding is needed

    def test_readings_end(self):
        self.wear()
        before = self.incidents.knowledge.match(1)["fits"]
        self.signals.move_clock(self.number, NOW + 5 * DAY)
        self.incidents.step(self.number, NOW + 5 * DAY)
        self.assertEqual(self.incidents.knowledge.match(1)["fits"], before)

    def review(self, found):
        self.wear()
        self.actions.finish_order(self.order(), "Seen", "Zhao", found=found)
        now = NOW + 4 * DAY
        self.incidents.store.db.execute("UPDATE incidents_alert SET ended = ?, back = ?", (now, now))
        self.incidents.confirm_cause(1, BELT, "Zhao")
        self.incidents.close(1, "Zhao")
        self.simulation.store.db.execute("INSERT INTO simulation_run (run, scenario, seed, content, state)"
                                         " VALUES (?, 'conveyor-wear', 1, ?, 'finished')", (self.number, json.dumps(
                                             json.loads((self.catalogue / "scenarios/conveyor-wear.json").read_text("utf-8")))))
        self.reviews.update()
        return self.reviews.show(1)

    def test_review(self):
        shown = self.review(BEARING)
        self.assertEqual(shown["finding"]["found"], BEARING)
        self.assertNotIn("failure_mode", {item["kind"] for item in shown["records"]})
        self.assertIn("Found on site by Zhao", self.run_aco("review", "1")[1])

    def test_review_of_another_fault(self):
        records = [item for item in self.review("other")["records"] if item["kind"] == "failure_change"]
        self.assertEqual(len(records), 1)
        self.assertIn("write the failure signs", records[0]["text"]["en"])


class Simulated(Airport):
    """Loose belt and jam, made with a fault file only."""

    def run_fault(self, start, minutes, length, **metrics):
        self.change_file("scenarios/conveyor-wear", lambda content: content.update(
            minutes=length, senders=["mec:controller:baggage-1", BELT],
            faults=[{"fault": "own", "target": BELT, "at_minute": start, "minutes": minutes}]))
        write_json(self.catalogue / "faults/own.json", {"name": "故障", "target": {"metrics": metrics}})
        self.open()
        self.collection.load("Li")
        self.incidents.load_failures("Li")
        self.run_scenario("conveyor-wear")
        return [self.incidents.show(item["number"]) for item in self.incidents.list(1)]

    @slow
    def test_loose_belt(self):
        week = 7 * DAY

        def rise(amount):
            return {"rise": {"per_s": amount / week, "clears_s": 60}}
        found = self.run_fault(0, None, 4 * 1440, belt_tension=rise(-1.05), vibration=rise(1), speed=rise(-0.16))
        self.assertEqual({item["failure"]["fits"][0]["failure"] for item in found if item["failure"]["fits"]}, {LOOSE})
        self.assertIn("belt tension has fallen slowly", self.run_aco("incident", str(found[0]["number"]))[1])

    def test_jammed_object(self):
        found = self.run_fault(600, 60, 640, motor_current={"factor": 1.5}, vibration={"factor": 1.5}, speed={"factor": 0.8})
        self.assertEqual({item["failure"]["fits"][0]["failure"] for item in found if item["failure"]["fits"]}, {JAM})


class Upgrade(Airport):
    def test_records_are_kept(self):
        self.open()
        self.run_scenario()

        def content():
            shown = {name: value for name, value in self.incidents.show(1).items()}
            return shown, self.actions.work_orders(), self.actions.show(1)
        before = content()
        self.close_all()
        db = sqlite3.connect(self.database, isolation_level=None)
        db.executescript(BEFORE_FAILURES)
        db.close()
        self.open()
        self.assertEqual(content(), before)
        self.assertEqual(len(self.incidents.load_failures("Li")["new"]), 5)
