import json

from .support import (CIRCUIT, CONVEYOR, DATABASE, DISPLAYS, GATEWAY, HALL, HOST, RELATIONS, ROOM, SERVICE, Case, ids,
                      paths, relation, resource, sample, write_json)


class Impact(Case):
    def test_spreads_to_dependents_and_services(self):
        self.load(*sample())
        result = self.graph().impact(DATABASE)
        self.assertEqual(paths(result), {SERVICE: [SERVICE], GATEWAY: [SERVICE, GATEWAY],
                                         DISPLAYS: [SERVICE, GATEWAY, DISPLAYS]})
        self.assertEqual(ids(result["services"]), [DISPLAYS])

    def test_power_failure_crosses_domains(self):
        self.load(*sample())
        result = self.graph().impact(CIRCUIT)
        self.assertLessEqual({CONVEYOR, HOST, DATABASE}, set(ids(result["resources"])))
        self.assertEqual(ids(result["services"]), [DISPLAYS])

    def test_no_airport_service(self):
        self.load(*sample())
        self.assertEqual(self.graph().impact(CONVEYOR)["services"], [])

    def test_unknown_resource(self):
        self.load(*sample())
        for query in (self.graph().impact, self.graph().causes):
            self.assertEqual(self.problems(query, "it:host:none"),
                             [("refused.unknown_resource", {"id": "it:host:none"})])

    def test_causes(self):
        self.load(*sample())
        found = paths(self.graph().causes(GATEWAY))
        self.assertEqual((found[SERVICE], found[DATABASE]), ([SERVICE], [SERVICE, DATABASE]))
        self.assertIn(CIRCUIT, found)
        self.assertNotIn(DISPLAYS, found)

    def test_each_relation_type_both_ways(self):
        one, other = "it:host:one", "it:host:two"
        for kind, affected in RELATIONS.items():
            if kind == "LOCATED_IN":
                continue
            self.load([resource(HALL), resource(ROOM), resource(one, location=HALL), resource(other)],
                      [relation(one, kind, other)])
            graph = self.graph()
            spread = {(start, hit) for start in (one, other) for hit in ids(graph.impact(start)["resources"])}
            caused = {(hit, start) for start in (one, other) for hit in ids(graph.causes(start)["resources"])
                      if hit in (one, other)}
            expected = {"source": {(other, one)}, "target": {(one, other)}, "none": set()}[affected]
            self.assertEqual((spread, caused), (expected, expected), kind)

    def test_names_of_both_sides(self):
        """A relation is called by its name from its source and by its reverse name from its target."""
        self.load(*sample())
        graph = self.graph()
        self.assertIn((HOST, "RUNS_ON", True, True), graph.around(DATABASE))
        self.assertIn((DATABASE, "RUNS_ON", False, True), graph.around(HOST))
        self.assertEqual(graph.types.side("RUNS_ON", False), "反向关系")
        paths = graph.paths()
        self.assertEqual(paths.direct_named(DATABASE, False)[HOST], ("RUNS_ON", True))  # the database runs on the host
        self.assertEqual(paths.direct_named(HOST, True)[DATABASE], ("RUNS_ON", False))  # the host hosts the database
        self.assertEqual(paths.direct_named(HOST, False)[CIRCUIT], ("POWERS", False))  # the host is powered by the circuit
        self.assertIn(f"反向关系: {DATABASE}", self.run_aco("show", HOST)[1])
        write_json(self.catalogue / "relations.json", {**json.loads((self.catalogue / "relations.json").read_text(encoding="utf-8")),
                                                       "RUNS_ON": {"affected": "source", "name": "运行于"}})
        self.assertIn(("refused.bad_type_file", {"file": "relations.json", "item": "RUNS_ON"}), self.problems(self.graph))

    def test_location(self):
        self.load([resource(ROOM), resource(HOST), resource("it:host:h2")])
        graph = self.graph()
        self.assertEqual(ids(graph.impact(ROOM)["resources"]), [HOST, "it:host:h2"])
        self.assertEqual(graph.impact(HOST)["resources"], [])
        self.assertEqual(ids(graph.causes(HOST)["resources"]), [ROOM])

    def test_circle(self):
        resources, relations = sample()
        self.load(resources, [*relations, relation(DATABASE, "DEPENDS_ON", GATEWAY)])
        self.assertEqual(ids(self.graph().impact(DATABASE)["resources"]), [SERVICE, GATEWAY])

    def test_shortest_path_and_order(self):
        resources, relations = sample()
        resources[4]["criticality"] = "P0"  # the gateway
        self.load(resources, [*relations, relation(GATEWAY, "DEPENDS_ON", DATABASE)])
        result = self.graph().impact(DATABASE)
        self.assertEqual(paths(result)[GATEWAY], [GATEWAY])
        self.assertEqual(ids(result["resources"]), [GATEWAY, SERVICE])


class Uncertain(Case):
    def check(self, resources, relations, entry):
        self.load(resources, relations)
        graph = self.graph()
        result = graph.impact(DATABASE)
        self.assertEqual((result["resources"], result["left_out"]), ([], [entry]))
        self.assertEqual([item["entry"] for item in graph.pending()], [entry])
        graph.confirm(entry, "Li")
        result = graph.impact(DATABASE)
        self.assertEqual((ids(result["resources"]), result["left_out"]), ([SERVICE, GATEWAY], []))
        self.assertEqual((graph.pending(), graph.history(SERVICE)[-1]["person"]), ([], "Li"))

    def test_waiting_relation(self):
        resources, relations = sample()
        relations[1].update(origin="discovery", confidence=0.5)
        self.check(resources, relations, f"{SERVICE} DEPENDS_ON {DATABASE}")

    def test_waiting_resource(self):
        resources, relations = sample()
        resources[3].update(origin="discovery", confidence=0.5)
        self.check(resources, relations, SERVICE)

    def test_limit_itself_is_enough(self):
        resources, relations = sample()
        relations[1].update(origin="discovery", confidence=0.7)
        self.load(resources, relations)
        self.assertEqual(self.graph().pending(), [])

    def test_changed_entry_waits_again(self):
        resources, relations = sample()
        relations[1].update(origin="discovery", confidence=0.5)
        self.load(resources, relations)
        self.graph().confirm(f"{SERVICE} DEPENDS_ON {DATABASE}", "Li")
        self.assertEqual(self.load(resources, relations)["pending"], 0)
        relations[1]["confidence"] = 0.4
        self.assertEqual(self.load(resources, relations)["pending"], 1)


class Find(Case):
    def test_filters(self):
        inner = resource("apt:room:inner", location=HALL)
        wanted = resource("mec:conveyor:c2", criticality="P0", location=inner["id"], tags=["line-a"])
        resources, relations = sample()
        self.load([*resources, inner, wanted, resource("it:host:h2", criticality="P0", location=HALL),
                   resource("mec:circuit:p2", criticality="P0")], relations)
        graph = self.graph()
        self.assertEqual(ids(graph.find(domain="MEC", location=HALL, criticality="P0")), [wanted["id"]])
        self.assertEqual(ids(graph.find(kind="conveyor")), [CONVEYOR, wanted["id"]])
        self.assertEqual(ids(graph.find(tag="line-a")), [wanted["id"]])
        self.assertEqual(len(graph.find()), 13)
        self.assertEqual(self.problems(graph.find, location="apt:room:none")[0][0], "refused.unknown_resource")
