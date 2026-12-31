import datetime
import sqlite3
from unittest import mock

from aco.graph.loading import Writer
from aco.graph.store import Store

from .support import (CIRCUIT, CONVEYOR, DATABASE, GATEWAY, HALL, HOST, ROOM, SERVICE, Case, ids, relation, resource,
                      sample, write_json)

BRIDGE = "mec:boarding-bridge:e01"


class Files(Case):
    def test_new_type_by_file_only(self):
        write_json(self.catalogue / "types/escalator.json",
                   {"domain": "MEC", "name": "自动扶梯", "always_safety_critical": True})
        escalator = "mec:escalator:es-1"
        resources, relations = sample()
        self.load([*resources, resource(escalator)], [*relations, relation(CIRCUIT, "POWERS", escalator)])
        graph = self.graph()
        self.assertTrue(graph.show(escalator)["safety_critical"])
        self.assertEqual(ids(graph.find(kind="escalator")), [escalator])
        self.assertIn(escalator, ids(graph.impact(CIRCUIT)["resources"]))

    def test_faulty_type_files(self):
        good = {"domain": "IT", "name": "类型"}
        for faulty, item in (({**good, "domain": "XX"}, "domain"), ({"domain": "IT"}, "name"), ([], "type"),
                             ({**good, "location": "yes"}, "location"), ({**good, "fields": []}, "fields"),
                             ({**good, "fields": {"a": {"kind": "date", "name": "日期"}}}, "a"),
                             ({**good, "fields": {"b": {"kind": "choice", "name": "选项"}}}, "b")):
            write_json(self.catalogue / "types/faulty.json", faulty)
            self.assertEqual(self.problems(self.graph),
                             [("refused.bad_type_file", {"file": "faulty.json", "item": item})])
        (self.catalogue / "types/faulty.json").write_text('{\n "a": }', encoding="utf-8")
        self.assertEqual(self.problems(self.graph)[0][1], {"file": "faulty.json", "line": 2, "column": 7})

    def test_faulty_relations_and_settings(self):
        write_json(self.catalogue / "relations.json", {"POWERS": {"affected": "both", "name": "供电"}})
        write_json(self.catalogue / "settings.json", {"confidence_limit": 2, "recheck_days": 0, "utc_offset": "Asia/Shanghai"})
        self.assertEqual([values["item"] for _, values in self.problems(self.graph)],
                         ["LOCATED_IN", "POWERS", "confidence_limit", "recheck_days", "utc_offset"])


class OwningSystem(Case):
    def test_faulty_file(self):
        for faulty, item in (([], "systems"), ({"Network": "网络"}, "Network"), ({"network": ""}, "network"), ({"network": None}, "network")):
            write_json(self.catalogue / "systems.json", faulty)
            self.assertEqual(self.problems(self.graph), [("refused.bad_type_file", {"file": "systems.json", "item": item})])
        (self.catalogue / "systems.json").unlink()  # an airport without systems
        self.assertEqual(self.graph().types.systems, {})

    def test_nothing_is_saved_when_it_is_unknown(self):
        self.assertEqual(self.problems(self.load, [resource(ROOM), resource(HOST, system="lost")]),
                         [("refused.unknown_owner", {"id": HOST, "system": "lost"})])
        self.assertEqual(self.graph().find(), [])

    def test_shown_found_and_changed(self):
        hosts = [resource(ROOM), resource(HOST, system="network"), resource("it:host:h2")]
        self.load(hosts)
        graph = self.graph()
        self.assertEqual([graph.show(name)["system"] for name in (HOST, "it:host:h2", ROOM)], ["network", None, None])
        self.assertEqual(ids(graph.find(system="network", kind="host")), [HOST])
        self.assertEqual(graph.find(system="handling"), [])
        self.assertEqual(self.problems(graph.find, system="lost"),
                         [("refused.no_such_system", {"system": "lost", "systems": "handling, network"})])
        self.assertIn("所属系统：网络系统", self.run_aco("show", HOST, "--lang", "zh-CN")[1])
        self.assertNotIn("Owning", self.run_aco("show", "it:host:h2", "--lang", "en")[1])
        self.assertIn(HOST, self.run_aco("find", "--system", "network", "--json")[1])
        code, _, error = self.run_aco("find", "--system", "lost", "--lang", "en")
        self.assertEqual(code, 1)
        self.assertIn("handling, network", error)
        hosts[1]["system"] = "handling"
        self.load(hosts)
        change = self.graph().history(HOST)[-1]
        self.assertEqual((change["field"], change["old"], change["new"]), ("system", "network", "handling"))
        self.assertIn("行李系统", self.run_aco("history", HOST, "--lang", "zh-CN")[1])

    def test_sources_that_disagree(self):
        self.load([resource(ROOM), resource(HOST, system="network"), resource("it:host:h2")])
        self.load([resource(HOST, system="handling"), resource("it:host:h2", system="network")], source="other")
        self.assertEqual({(item["entry"], item["current"], item["other"]) for item in self.graph().conflicts()},
                         {(HOST, "network", "handling"), ("it:host:h2", None, "network")})
        self.graph().decide(1, True, "Li")
        self.assertEqual(self.graph().show(HOST)["system"], "handling")

    def test_entry_of_an_earlier_version(self):
        """Loaded before there were systems: it has none, and the next loading sets it."""
        self.load([resource(ROOM), resource(HOST)])
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE graph_resource SET content = json_remove(content, '$.system')")
        db.close()
        self.assertIsNone(self.graph().show(HOST)["system"])
        self.assertEqual(self.graph().find(system="network"), [])
        self.assertEqual(self.load([resource(ROOM), resource(HOST, system="network")])["changed"], 1)


class Checks(Case):
    def refused(self, resources=(), relations=()):
        everything, links = sample()
        changed = {item["id"] for item in resources}
        kept = [item for item in everything if item["id"] not in changed]
        return self.problems(self.load, [*kept, *resources], [*links, *relations])

    def test_each_refusal(self):
        length = {"length_m": 10}
        for item, key, field in (
                (resource("it:Database:x"), "bad_id", None),
                (resource("it:unknown:x"), "unknown_type", None),
                (resource("it:conveyor:x"), "wrong_domain", None),
                (resource(CONVEYOR, team=None), "missing_field", "team"),
                (resource(CONVEYOR, location=None), "missing_field", "location"),
                (resource(CONVEYOR, status=None), "missing_field", "status"),
                (resource(CONVEYOR, fields={}), "missing_field", "length_m"),
                (resource(CONVEYOR, colour="red"), "unknown_field", "colour"),
                (resource(CONVEYOR, fields={**length, "colour": "red"}), "unknown_field", "colour"),
                (resource(CONVEYOR, criticality="P9"), "bad_value", "criticality"),
                (resource(CONVEYOR, status="broken"), "bad_value", "status"),
                (resource(CONVEYOR, tags="a"), "bad_value", "tags"),
                (resource(CONVEYOR, system="lost"), "unknown_owner", None),
                (resource(CONVEYOR, system=["network"]), "unknown_owner", None),
                (resource(ROOM, system="network"), "unknown_field", "system"),
                (resource(CONVEYOR, fields=[]), "bad_value", "fields"),
                (resource(CONVEYOR, fields={"length_m": "10"}), "bad_value", "length_m"),
                (resource(CONVEYOR, fields={**length, "reversible": 1}), "bad_value", "reversible"),
                (resource(CONVEYOR, fields={**length, "protocol": "C"}), "bad_value", "protocol"),
                (resource(CONVEYOR, origin="rumour"), "bad_value", "origin"),
                (resource(CONVEYOR, confidence=1.5), "bad_value", "confidence"),
                (resource(CONVEYOR, origin="discovery"), "missing_field", "confidence"),
                (resource(CONVEYOR, location="apt:room:none"), "unknown_location", None),
                (resource(CONVEYOR, location=HOST), "unknown_location", None),
                (resource(BRIDGE, safety_critical=False), "must_be_critical", None)):
            key_found, values = self.refused([item])[0]
            self.assertEqual((key_found, values.get("field")), (f"refused.{key}", field))
            self.assertIn(item["id"], values["id"])

    def test_each_refused_relation(self):
        for item, key, values in (
                (relation(DATABASE, "DEPENDS_ON", "it:host:none"), "unknown_end",
                 {"entry": f"{DATABASE} DEPENDS_ON it:host:none", "id": "it:host:none"}),
                (relation(DATABASE, "LIKES", HOST), "unknown_relation_type",
                 {"entry": f"{DATABASE} LIKES {HOST}", "type": "LIKES"}),
                (relation(DATABASE, "RUNS_ON", HOST), "duplicate", {"entry": f"{DATABASE} RUNS_ON {HOST}"})):
            self.assertEqual(self.refused(relations=[item]), [(f"refused.{key}", values)])
        self.assertEqual(self.refused(relations=[{"source": DATABASE}])[0][0], "refused.bad_relation")

    def test_every_error_is_listed(self):
        found = self.refused([resource(CONVEYOR, team=None), resource(DATABASE, criticality="high")],
                             [relation(DATABASE, "DEPENDS_ON", "it:host:none")])
        self.assertEqual([key for key, _ in found],
                         ["refused.missing_field", "refused.bad_value", "refused.unknown_end"])

    def test_files(self):
        graph = self.graph()
        folder = self.folder / "new"
        self.assertEqual(self.problems(graph.load, folder, "a", "Li")[0][0], "refused.no_files")
        write_json(folder / "a.json", {"resource": []})
        (folder / "b.json").write_text("{", encoding="utf-8")
        self.assertEqual([key for key, _ in self.problems(graph.load, folder, "a", "Li")],
                         ["refused.bad_structure", "refused.bad_json"])
        self.assertEqual(self.problems(graph.load, folder, "a", " ")[0][0], "refused.no_name")

    def test_stored_entries_must_fit_changed_types(self):
        self.load(*sample())
        (self.catalogue / "types/circuit.json").unlink()
        found = self.problems(self.load, [resource("it:host:h2")], source="other")
        self.assertEqual(found, [("refused.unknown_type", {"id": CIRCUIT, "type": "circuit"})])


class Database(Case):
    def test_content_stays(self):
        self.load(*sample())
        first = self.graph().show(CONVEYOR)
        self.assertEqual((first["domain"], first["type"], first["fields"]), ("MEC", "conveyor", {"length_m": 10}))
        self.assertEqual(set(first), set(self.graph().show(DATABASE)))
        tables = {row[0] for row in self.graph().store.rows("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertEqual(tables, {"area_version", "graph_resource", "graph_relation", "graph_history",
                                  "graph_conflict",
                                  "people_person", "people_message", "people_refusal", "people_session", "people_signin"})

    def test_other_files_are_refused(self):
        other = self.folder / "other.db"
        connection = sqlite3.connect(other)
        connection.execute("CREATE TABLE mine (a)")
        connection.close()
        text = self.folder / "text.db"
        text.write_text("no database" * 100)
        for path in (other, text):
            self.assertEqual(self.problems(Store, path, create=True)[0][0], "refused.bad_database")
        self.assertEqual(self.problems(Store, self.folder / "none.db")[0][0], "refused.no_database")

    def test_other_version_is_refused(self):
        self.graph().store.db.execute("UPDATE area_version SET version = 99")
        self.assertEqual(self.problems(self.graph)[0][0], "refused.bad_database")

    def test_second_writer_is_refused(self):
        first, second = self.graph(), Store(self.database, wait=0.05)
        self.addCleanup(second.close)

        def write():
            with second.change():
                pass

        with first.store.change():
            self.assertEqual(self.problems(write)[0][0], "refused.busy")


class Loading(Case):
    def count(self, result):
        return tuple(result[name] for name in ("added", "changed", "removed", "unchanged"))

    def test_first_and_repeated_load(self):
        self.assertEqual(self.count(self.load(*sample())), (15, 0, 0, 0))
        self.assertEqual(self.count(self.load(*sample())), (0, 0, 0, 15))
        self.assertEqual(len(self.graph().history(CONVEYOR)), 2)  # the resource and its relation

    def test_change(self):
        resources, relations = sample()
        self.load(resources, relations, now=datetime.datetime(2026, 1, 2, tzinfo=datetime.UTC))
        resources[6]["fields"] = {"length_m": 12}
        result = self.load(resources, relations, person="Wang", now=datetime.datetime(2026, 2, 2, tzinfo=datetime.UTC))
        self.assertEqual(self.count(result), (0, 1, 0, 14))
        self.assertEqual(self.graph().show(CONVEYOR)["fields"]["length_m"], 12)
        self.assertEqual(self.graph().history(CONVEYOR)[-1],
                         {"at": "2026-02-02T00:00:00Z", "change": "changed", "entry": CONVEYOR, "source": "main",
                          "field": "fields.length_m", "person": "Wang", "old": 10, "new": 12})

    def test_removal(self):
        resources, relations = sample()
        self.load(resources, relations)
        fewer = [item for item in relations if item["target"] != CONVEYOR]
        self.assertEqual(self.count(self.load(resources, fewer)), (0, 0, 1, 14))
        for end in (CIRCUIT, CONVEYOR):
            last = self.graph().history(end)[-1]
            self.assertEqual((last["change"], last["entry"], last["source"]),
                             ("removed", f"{CIRCUIT} POWERS {CONVEYOR}", "main"))
            self.assertTrue(last["at"])
        self.load([item for item in resources if item["id"] != CONVEYOR], fewer)
        self.assertEqual(self.graph().history(CONVEYOR)[-1]["entry"], CONVEYOR)
        self.assertEqual(self.problems(self.graph().show, CONVEYOR)[0][0], "refused.unknown_resource")

    def test_refused_and_interrupted_loads_change_nothing(self):
        resources, relations = sample()
        self.load(resources, relations)
        before = list(self.graph().store.db.iterdump())
        resources[6]["name"] = "新名称"
        self.problems(self.load, resources, [*relations, relation(HOST, "RUNS_ON", "it:host:none")])
        self.assertEqual(list(self.graph().store.db.iterdump()), before)
        with (mock.patch.object(Writer, "relations", side_effect=KeyboardInterrupt),
              self.assertRaises(KeyboardInterrupt)):
            self.load(resources, relations)
        self.assertEqual(list(self.graph().store.db.iterdump()), before)

    def test_check_saves_nothing(self):
        resources, relations = sample()
        self.load(resources, relations)
        before = list(self.graph().store.db.iterdump())
        resources[6]["name"] = "新名称"
        self.assertEqual(self.count(self.load([*resources, resource("it:host:h2")], relations[1:], check=True)),
                         (1, 1, 1, 13))
        self.assertEqual(list(self.graph().store.db.iterdump()), before)


class Sources(Case):
    def setUp(self):
        super().setUp()
        self.load(*sample())

    def other(self, **changes):
        return self.load([resource(CONVEYOR, **changes)], source="other", person="Wang")

    def test_same_value(self):
        self.assertEqual(self.other()["unchanged"], 1)
        self.assertEqual(self.graph().conflicts(), [])

    def test_different_value_waits_for_a_decision(self):
        self.assertEqual(self.other(location=ROOM)["conflicts"], 1)
        graph = self.graph()
        conflict = graph.conflicts()[0]
        self.assertEqual((conflict["field"], conflict["current"], conflict["owner"], conflict["other"],
                          conflict["source"]), ("location", HALL, "main", ROOM, "other"))
        self.assertIn(CONVEYOR, ids(graph.impact(HALL)["resources"]))
        self.assertNotIn(CONVEYOR, paths_from_room(graph))
        self.assertEqual(self.other(location=ROOM)["conflicts"], 1)  # not listed twice

    def test_keep_the_current_value(self):
        self.other(location=ROOM)
        self.graph().decide(1, False, "Li")
        self.assertEqual(self.graph().show(CONVEYOR)["location"], HALL)
        last = self.graph().history(CONVEYOR)[-1]
        self.assertEqual((last["change"], last["old"], last["new"], last["person"]), ("kept", HALL, ROOM, "Li"))
        self.assertEqual(self.other(location=ROOM)["conflicts"], 0)
        self.assertEqual(self.other(status="standby")["conflicts"], 1)  # a new value is a new conflict

    def test_use_the_other_value(self):
        self.other(location=ROOM)
        self.graph().decide(1, True, "Li")
        for _ in range(2):
            self.assertIn(CONVEYOR, paths_from_room(self.graph()))
            self.load(*sample())  # the owner still sends its old value
            self.other(location=ROOM)
            self.assertEqual(self.graph().conflicts(), [])
        self.assertEqual(self.problems(self.graph().decide, 1, True, "Li")[0][0], "refused.no_conflict")

    def test_owner_takes_over_the_other_value(self):
        self.other(location=ROOM)
        resources, relations = sample()
        resources[6]["location"] = ROOM
        self.load(resources, relations)
        self.assertEqual(self.graph().conflicts(), [])

    def test_decision_for_a_place_that_is_gone(self):
        resources, relations = sample()
        shed = resource("apt:room:shed")
        self.load([*resources, shed], relations)
        self.other(location=shed["id"])
        self.load(resources, relations)
        self.assertEqual(self.problems(self.graph().decide, 1, True, "Li")[0][0], "refused.unknown_location")
        self.assertEqual(len(self.graph().conflicts()), 1)

    def test_entry_that_another_source_needs(self):
        self.load([], [relation(GATEWAY, "DEPENDS_ON", HOST)], source="other")
        resources, relations = sample()
        found = self.problems(self.load, [item for item in resources if item["id"] != HOST],
                              [item for item in relations if item["target"] != HOST])
        self.assertEqual(found, [("refused.still_needed", {"id": HOST, "source": "other",
                                                          "entry": f"{GATEWAY} DEPENDS_ON {HOST}"})])

    def test_relation_from_another_source_stands(self):
        self.load([], [relation(GATEWAY, "DEPENDS_ON", HOST)], source="other")
        self.load(*sample())
        direct = [hit for hit in self.graph().impact(HOST)["resources"] if len(hit["path"]) == 1]
        self.assertEqual(ids(direct), [GATEWAY, DATABASE])


def paths_from_room(graph):
    """Resources inside the room itself, without those that are affected in other ways."""
    return [hit["id"] for hit in graph.impact(ROOM)["resources"] if hit["path"][0]["relation"] == "LOCATED_IN"
            and len(hit["path"]) == 1]


class Upkeep(Case):
    def test_refusals_of_the_commands(self):
        for command in (("pending",), ("conflicts",), ("stale",), ("history", HOST), ("confirm", HOST, "--by", "Li"),
                        ("decide", "1", "--use", "other", "--by", "Li")):
            code, _, error = self.run_aco(*command)
            self.assertEqual(code, 1)
            self.assertIn("does not exist yet", error)
        self.assertFalse(self.database.exists())
        self.load(*sample())
        for command, text in ((("history", "it:host:none"), "it:host:none does not exist."),
                              (("confirm", "it:host:none", "--by", "Li"), "it:host:none does not exist."),
                              (("decide", "1", "--use", "other", "--by", "Li"), "no open conflict with the number 1")):
            code, _, error = self.run_aco(*command)
            self.assertEqual(code, 1)
            self.assertIn(text, error)

    def test_entries_to_check(self):
        day = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
        self.load(*sample(), now=day)
        graph, later = self.graph(), day + datetime.timedelta(days=181)
        self.assertEqual(graph.stale(day + datetime.timedelta(days=180)), [])
        self.load(*sample(), now=later)  # loading again is no confirmation
        self.assertEqual(len(graph.stale(later)), 15)
        entry = f"{GATEWAY} DEPENDS_ON {SERVICE}"
        graph.confirm(entry, "Li", later)
        listed = [item["entry"] for item in graph.stale(later)]
        self.assertEqual(len(listed), 14)
        self.assertNotIn(entry, listed)
        self.assertIn(GATEWAY, ids(graph.impact(DATABASE)["resources"]))

    def test_confirmation(self):
        self.load(*sample())
        graph = self.graph()
        self.assertEqual(self.problems(graph.confirm, "it:host:none", "Li")[0][0], "refused.unknown_entry")
        self.assertEqual(self.problems(graph.confirm, HOST, " ")[0][0], "refused.no_name")
        graph.confirm(HOST, "Li", datetime.datetime(2026, 5, 1, tzinfo=datetime.UTC))
        shown = graph.show(HOST)
        self.assertEqual((shown["confirmed_by"], shown["confirmed_at"]), ("Li", "2026-05-01T00:00:00Z"))
        self.assertEqual(graph.history(HOST)[-1]["change"], "confirmed")
