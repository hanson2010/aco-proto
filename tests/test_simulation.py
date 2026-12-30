import json
import shutil
from unittest import mock

from aco.graph.service import Graph
from aco.pkg import times

from .support import Airport, enter, slow

DATABASE, GATEWAY, CORE = "it:database:fids-01", "it:gateway:flight-info", "it:application:fids-core"


class Runs(Airport):
    def data(self, run):
        """Everything stored for one run, without the numbers that the store gives."""
        rows = self.signals.store.rows
        return ([tuple(row) for row in rows("SELECT point, at, value, quality FROM signals_reading WHERE run = ?", run)],
                [tuple(row) for row in rows("SELECT kind, source, id, resource, at, content FROM signals_event"
                                            " WHERE run = ? ORDER BY number", run)])

    def test_same_seed_on_empty_stores(self):
        found = []
        for _ in range(2):
            self.database.write_bytes(Airport.loaded)
            self.open()
            incident = self.run_scenario(seed=5)
            found.append((self.data(1), incident))
            self.close_all()
            for end in ("-wal", "-shm"):
                self.database.with_name(self.database.name + end).unlink(missing_ok=True)
        self.assertEqual(*found)

    def test_runs_stay_apart(self):
        self.open()
        first = self.run_scenario()
        second = self.run_scenario()
        self.assertEqual(self.data(1), self.data(2))
        self.assertNotEqual(first["number"], second["number"])
        for candidate in second["candidates"]:
            for item in candidate["evidence"]:
                if item["kind"] in ("log", "trace", "change"):
                    row, = self.signals.store.rows("SELECT run FROM signals_event WHERE number = ?", item["number"])
                    self.assertEqual(row["run"], 2)
        self.assertEqual(self.incidents.store.rows("SELECT count(*) FROM incidents_alert WHERE run = 2")[0][0], 12)

    def test_other_seed_gives_other_values(self):
        self.open()
        self.run_scenario(seed=1)
        self.run_scenario(seed=2)
        self.assertNotEqual(self.data(1)[0], self.data(2)[0])

    def test_stopped_run(self):
        self.open()
        with mock.patch.object(self.incidents, "step", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.simulation.run("load-peak")
        self.assertEqual(self.simulation.runs()[0]["state"], "stopped")

    def test_real_time_waits_for_each_step(self):
        self.open()
        waited = []
        with mock.patch("aco.simulation.service.time.sleep", waited.append), \
                mock.patch("aco.simulation.service.time.monotonic", lambda: 0):
            self.simulation.run(self.scenario(minutes=1), real_time=True)
        self.assertEqual(waited, list(range(0, 61, 5)))


class Scenarios(Airport):
    def setUp(self):
        super().setUp()
        self.open()

    def highest(self, resource, metric):
        return max(item.value for item in self.signals.readings(1, resource, metric, 0, 2**40))

    def test_configuration_fault(self):
        self.run_scenario()
        changes = self.signals.events(1, "change", None, 0, 2**40).items
        self.assertEqual([item.resource for item in changes], [DATABASE])
        logs = self.signals.events(1, "log", DATABASE, 0, 2**40).items
        self.assertTrue(any("connections are in use" in item.content["text"] for item in logs))
        spans = self.signals.events(1, "trace", DATABASE, 0, 2**40).items
        self.assertGreater(max(span.content["duration_ms"] for span in spans), 700)
        alerts = self.incidents.show(1)["alerts"]
        self.assertEqual(sorted((alert["resource"].split(":")[2], alert["metric"]) for alert in alerts), sorted(
            [("fids-01", "connections_used"), ("fids-01", "refused_connections")]
            + [(f"fids-{name}", metric) for name in ("core", "search", "layout")
               for metric in ("response_time", "error_share")]
            + [("flight-info", metric) for metric in ("response_time", "error_share", "waiting_requests",
                                                      "completed_requests")]))
        self.assertLess(times.parse(changes[0].content.get("at") or times.text(changes[0].at)),
                        times.parse(alerts[0]["started"]))

    def test_load_peak(self):
        self.run_scenario("load-peak")
        self.assertGreater(self.highest(GATEWAY, "response_time"), 400)
        self.assertEqual(self.signals.events(1, "change", None, 0, 2**40).state, "empty")

    def test_fault_without_spread(self):
        fault = {"fault": "connection-leak", "target": DATABASE, "at_minute": 10, "minutes": 10, "spread": False}
        incident = self.run_scenario(self.scenario(faults=[fault]))
        self.assertEqual(incident["affected"], [{"resource": DATABASE, "state": "abnormal"}])

    def test_strength_start_and_duration(self):
        fault = {"fault": "connection-leak", "target": DATABASE, "at_minute": 5, "minutes": 3, "strength": 0.5}
        self.run_scenario(self.scenario(faults=[fault]))
        self.assertAlmostEqual(self.highest(DATABASE, "refused_connections"), 30)
        start = int(times.parse("2026-12-12T00:00:00Z").timestamp())
        abnormal = [item.at - start for item in self.signals.readings(1, DATABASE, "refused_connections", start, 2**40)
                    if item.value > 5]
        self.assertEqual((abnormal[0], abnormal[-1]), (300, 465))

    def test_faulty_scenarios(self):
        fault = {"fault": "connection-leak", "target": "it:database:none", "at_minute": 10}
        self.assertEqual(self.problems(self.simulation.run, self.scenario(faults=[fault])),
                         [("refused.unknown_target", {"file": "changed.json", "id": "it:database:none"})])
        self.assertEqual(self.simulation.runs(), [])
        for changes, item in (({"start": "2026-12-12T08:00:00"}, "start"), ({"minutes": 0}, "minutes"),
                              ({"senders": []}, "senders"), ({"expected": {}}, "expected"),
                              ({"changes": [{"resource": DATABASE}]}, "changes.at_minute"),
                              ({"unreadable": [{"source": "smells", "at_minute": 1}]}, "unreadable")):
            self.assertEqual([values["item"] for _, values in
                              self.problems(self.simulation.run, self.scenario(**changes))], [item])
        for name in ("none", "../usual"):
            self.assertEqual(self.problems(self.simulation.run, name)[0][0], "refused.unknown_scenario")
        scenario = self.scenario(faults=[{**fault, "target": DATABASE, "fault": "none"}])
        self.assertEqual(self.problems(self.simulation.run, scenario)[0][1], {"file": "none.json", "item": "target"})
        self.change_file("faults/connection-leak",
                         lambda content: content["target"]["metrics"].update(query_time={"double": 2}))
        self.assertEqual(self.problems(self.simulation.run, "configuration-fault")[0][1],
                         {"file": "connection-leak.json", "item": "query_time"})

    def test_groups(self):
        groups = self.simulation.scenario_groups()
        self.assertNotIn(None, [group["name"] for group in groups])  # every scenario of the sample has a group
        content = json.loads((self.catalogue / "scenario-groups.json").read_text(encoding="utf-8"))
        named = [name for group in content for name in group["scenarios"]]
        self.assertEqual((sorted(named), len(named)), (sorted(self.simulation.scenarios()), len(set(named))))
        self.assertEqual([[item["name"] for item in group["scenarios"]] for group in groups], [group["scenarios"] for group in content])
        self.scenario(minutes=45)
        self.assertEqual([(group["name"], [(item["name"], item["minutes"]) for item in group["scenarios"]])
                          for group in self.simulation.scenario_groups()[-1:]], [(None, [("changed", 45)])])
        output = self.run_aco("scenarios")[1]
        for text in ("\nBaggage handling\n  conveyor-week  ", "(25 min)", "(7 days)", "(1 day)", "(12 hours)", "\nOther scenarios\n  changed  "):
            self.assertIn(text, output)
        self.change_file("scenario-groups", lambda content: content[0].pop("name"))
        self.assertEqual(self.problems(self.simulation.scenario_groups)[0][0], "refused.bad_type_file")

    def test_commands(self):
        self.assertIn("configuration-fault  A wrong database setting", self.run_aco("scenarios")[1])
        self.assertIn("configuration-fault  错误的数据库配置", self.run_aco("scenarios", "--lang", "zh")[1])
        self.assertIn("There is no run yet", self.run_aco("runs")[1])
        self.assertIn("The result is as expected.", self.run_aco("run", "load-peak", "--seed", "3")[1])
        self.assertIn("结果与预期一致", self.run_aco("run", "configuration-fault", "--lang", "zh")[1])
        self.assertIn("1. load-peak, seed 3, simulated start 12 Dec 2026 08:00:00 UTC+08:00: as expected",
                      self.run_aco("runs")[1])
        code, _, error = self.run_aco("run", "none")
        self.assertEqual(code, 1)
        self.assertIn("The scenario none does not exist", error)


class Scoring(Airport):
    def setUp(self):
        super().setUp()
        self.open()

    def wrong(self, **expected):
        content = {"incidents": 1, "cause": DATABASE, "kind": "degraded", "trigger": DATABASE, **expected}
        self.run_scenario(self.scenario(expected=content))
        return [(check["check"], check["expected"], check["found"])
                for check in self.result["score"]["checks"] if not check["right"]]

    @slow
    def test_match_and_mismatch(self):
        self.assertEqual(self.wrong(), [])
        self.assertEqual(self.wrong(cause=GATEWAY), [("cause", GATEWAY, DATABASE)])
        self.assertEqual(self.wrong(incidents=2), [("incidents", 2, 1)])
        self.assertEqual(self.wrong(trigger=None, kind="failed"),
                         [("kind", "failed", "degraded"), ("trigger", "none", DATABASE)])
        output = self.run_aco("run", "changed")[1]
        self.assertIn("kind of cause: expected failed, found degraded", output)

    def test_conclusion_that_is_not_allowed(self):
        host = "it:host:a-01"
        for state, wrong in (("abnormal", []), ("unknown", [("not_allowed", None, "unknown")])):
            name = self.scenario(senders=[host], traces=[], faults=[], changes=[],
                                 silent=[{"resource": host, "at_minute": 10, "minutes": 10}],
                                 expected={"incidents": 1, "cause": "unknown", "kind": "silent", "trigger": None,
                                           "not_allowed": [{"resource": host, "state": state}]})
            self.run_scenario(name)
            self.assertEqual([(check["check"], check["expected"], check["found"]) for check in
                              self.result["score"]["checks"] if check["check"] == "not_allowed"], wrong)

    def test_wrong_story_is_refused(self):
        self.open()
        self.assertNotIn("story", self.simulation.files.scenario("apoc-old-data"))  # it is not part of what runs
        for wrong in ({}, {"about": "a", "answer": "b", "events": [{"text": "c"}]}, {"about": "a", "events": []}):
            name = self.scenario("apoc-old-data", story=wrong)
            self.assertEqual(self.problems(self.simulation.run, name)[0][1]["item"], "story")
            self.assertNotIn(name, self.simulation.stories())

    def test_quiet_scenario(self):
        self.assertIsNone(self.run_scenario(self.scenario(faults=[], changes=[], expected={"incidents": 0})))
        self.assertTrue(self.result["score"]["right"])

    def test_analysis_does_not_depend_on_the_answer(self):
        def incident():
            found = self.run_scenario("changed")
            return {name: found[name] for name in ("confidence", "result", "trigger", "affected")} | {
                "candidates": [(item["resource"], item["points"]) for item in found["candidates"]]}, self.result["score"]

        self.scenario()
        before, right = incident()
        self.scenario(expected={"incidents": 1, "cause": GATEWAY, "kind": "failed", "trigger": None})
        after, wrong = incident()
        before["trigger"]["change"].pop("number"), after["trigger"]["change"].pop("number")
        self.assertEqual(before, after)
        self.assertEqual((right["right"], wrong["right"]), (True, False))


class WholeChain(Airport):
    @slow
    def test_both_scenarios_with_other_seeds(self):
        self.open()
        for seed in (1, 2, 3):
            for name in ("configuration-fault", "load-peak"):
                incident = self.run_scenario(name, seed=seed)
                self.assertTrue(self.result["score"]["right"], (name, seed, self.result))
                fault = times.parse("2026-12-12T00:10:00Z")
                first = self.incidents.store.rows("SELECT min(until) FROM incidents_analysis WHERE incident = ?",
                                                  incident["number"])[0][0]
                self.assertLessEqual(first - fault.timestamp(), 120)

    def without(self, *services):
        """The confidence when the graph of the analysis lacks the link between these services and the database."""
        database = self.folder / f"graph-{len(services)}.db"
        folder = self.folder / f"airport-{len(services)}"
        shutil.copytree(self.catalogue / "airport", folder)
        path = folder / "applications.json"
        lines = [line for line in path.read_text(encoding="utf-8").split("\n") if not any(
            f'"it:application:fids-{name}", "type": "DEPENDS_ON", "target": "{DATABASE}"' in line for name in services)]
        path.write_text("\n".join(lines), encoding="utf-8")
        enter(database)
        graph = Graph(database, self.catalogue, create=True)
        self.addCleanup(graph.close)
        self.assertEqual(graph.load(folder, "airport", "Li")["added"], 1087 - len(services))
        self.open(graph)
        return self.run_scenario()

    def test_relation_missing_in_the_graph_of_the_analysis(self):
        incident = self.without("core")
        self.assertEqual((incident["cause"], incident["confidence"]), (DATABASE, 0.91))
        self.without("core", "search", "layout")
        results = {item["cause"]: item["result"] for item in self.incidents.list(self.result["run"])}
        self.assertFalse(self.result["score"]["right"])
        self.assertTrue(all(result != "likely" for result in results.values()), results)
