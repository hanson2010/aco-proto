import sqlite3

from aco.people.service import RIGHTS, People
from aco.pkg import settings
from aco.pkg.errors import Refused

from .support import Case, sample
from .test_actions import DATABASE, Recovery

DISPLAYS = "apt:service:flight-displays-east"


class Roles(Case):
    def people(self):
        people = People(self.database, create=True)
        self.addCleanup(people.close)
        return people

    def test_first_person_is_an_admin(self):
        code, _, error = self.run_aco("person", "Li", "--role", "duty-manager")
        self.assertEqual(code, 1, error)
        people = self.people()
        self.assertEqual(people.list(), [])
        self.assertEqual(self.problems(people.set_role, "Li", "supervisor", "Li")[0][0], "refused.no_people")
        self.assertEqual(self.problems(people.need, "Li", "see", "x")[0][0], "refused.no_people")
        self.assertEqual(self.run_aco("person", "Li", "--role", "admin")[0], 0)
        self.assertEqual(people.admins(), ["Li"])

    def test_people_are_changed_by_admins(self):
        people = self.people()
        people.set_role("Li", "admin", "Li")
        people.set_role("Wang", "admin", "Li")
        people.set_role("Zhao", "supervisor", "Wang")
        self.assertEqual(self.problems(people.set_role, "Chen", "duty-manager", "Zhao")[0][0], "refused.role")
        self.assertEqual(self.problems(people.set_role, "Chen", "boss", "Li")[0][0], "refused.unknown_role")
        self.assertEqual(self.problems(people.set_role, " ", "supervisor", "Li")[0][0], "refused.no_name")
        self.assertEqual(self.problems(people.set_role, "Chen", None, "Li")[0][0], "refused.unknown_person")
        people.set_role("Wang", None, "Li")
        self.assertIsNone(people.person("Wang"))
        self.assertEqual(self.problems(people.need, "Wang", "see", "x")[0][0], "refused.no_role")
        self.assertIn("aco person Wang --role ROLE --by Li", self.run_aco("person", "Wang", "--role", "admin", "--by", "Wang")[2])
        self.assertIn("aco person Wang --role ROLE --by Li", self.run_aco("me", "Wang", "--db", str(self.database), own=False)[2])
        self.assertEqual([item["name"] for item in people.list()], ["Li", "Zhao"])

    def test_last_admin_stays(self):
        people = self.people()
        people.set_role("Li", "admin", "Li")
        for role in ("supervisor", "duty-manager", None):
            self.assertEqual(self.problems(people.set_role, "Li", role, "Li")[0][0], "refused.last_admin")
        people.set_role("Wang", "admin", "Li")
        people.set_role("Li", "supervisor", "Li")
        self.assertEqual(people.admins(), ["Wang"])


class Entry(Case):
    def setUp(self):
        super().setUp()
        self.load(*sample())

    def test_person_without_a_role(self):
        commands = (("find",), ("people",), ("pending",), ("messages",))
        for command in commands:
            code, _, error = self.run_aco(*command, "--by", "Nobody")
            self.assertEqual((code, "Nobody" in error), (1, True), command)
        refusals = self.graph().people.refusals()
        self.assertEqual(sorted((item["person"], item["request"]) for item in refusals),
                         sorted(("Nobody", name) for name, in commands))

    def test_nobody_is_known(self):
        settings.save(person=None)
        self.assertEqual(self.run_aco("find")[0], 1)
        for command in (("--help",), ("lang",), ("me",)):
            self.assertEqual(self.run_aco(*command, own=False)[0], 0, command)

    def test_me(self):
        self.run_aco("me", "Chen", "--db", str(self.database), own=False)
        code, _, error = self.run_aco("load", str(self.files()), "--source", "x")
        self.assertEqual((code, "duty-manager" in error), (1, True), error)

    def test_two_people_have_their_own_language(self):
        people = self.graph().people
        people.set_own("Chen", language="zh-CN")
        self.assertIn("值班经理", self.run_aco("people", "--by", "Chen")[1])
        self.assertIn("duty manager", self.run_aco("people", "--by", "Li")[1])
        self.assertIn("duty manager", self.run_aco("people", "--by", "Chen", "--lang", "en")[1])
        self.run_aco("lang", "zh-CN", "--db", str(self.database), own=False)
        self.assertEqual(people.person("Zhao")["language"], "zh-CN")


class Rights(Recovery):
    def test_every_decision(self):
        """Everybody tries each decision. Only the role may decide about a refusal for it."""
        self.start()
        folder = self.files([], [], "nothing")
        graph, work, simulation = self.graph_area, self.incidents, type(self.simulation)
        calls = {
            "site": [lambda who: self.actions.report("x", "x", who), lambda who: self.actions.inspected("x", "x", who),
                     lambda who: self.reviews.change_follow_up(9, who)],
            "go_on": [lambda who: simulation.go_on(self.simulation, 9, person=who)],
            "run": [lambda who: self.signals.receive(1, [], who), lambda who: simulation.run(self.simulation, "none", person=who)],
            "work": [lambda who: work.take(1, who), lambda who: work.confirm_cause(1, "x", who),
                     lambda who: work.announce(["x"], 0, 5, "x", who), lambda who: work.end_maintenance(9, who),
                     lambda who: self.actions.request(1, "x", who)],
            "decide": [lambda who: self.actions.approve(1, who), lambda who: self.actions.reject(1, "", who),
                       lambda who: self.actions.clear("x", "x", who),
                       lambda who: self.reviews.accept(9, who), lambda who: self.reviews.decline(9, "x", who)],
            "data": [lambda who: graph.load(folder, "x", who), lambda who: graph.confirm("it:host:none", who),
                     lambda who: graph.decide(9, True, who)],
            "manage": [lambda who: self.actions.set_mode("act", who), lambda who: self.signals.remove_old(1, who),
                       lambda who: graph.people.set_role("Zhao", "supervisor", who)]}
        may = {"site": ("Qian", "Zhao", "Li"), "go_on": ("Qian", "Zhao", "Li"), "run": ("Zhao", "Li"), "work": ("Zhao", "Li"),
               "decide": ("Zhao", "Li"), "data": ("Li",), "manage": ("Li",)}
        refused = 0
        for right, requests in calls.items():
            for place, call in enumerate(requests):
                for who in ("Chen", "Qian", "Zhao", "Li"):
                    keys = []
                    try:
                        call(who)
                    except Refused as error:
                        keys = [key for key, _ in error.problems]
                    self.assertEqual(bool({"refused.role", "refused.not_escalated"} & set(keys)), who not in may[right], (right, place, who, keys))
                    refused += who not in may[right]
        self.assertEqual(len(graph.people.refusals()), refused)
        self.assertEqual({"see", *calls}, {right for rights in RIGHTS.values() for right in rights})

    def test_duty_manager_changes_own_settings(self):
        people = self.graph_area.people
        people.set_own("Chen", language="zh-CN", view="business")
        self.incidents.choose("Chen", services=[DISPLAYS])
        person = people.person("Chen")
        self.assertEqual((person["role"], person["language"], person["view"], person["choice"]["services"]),
                         ("duty-manager", "zh-CN", "business", [DISPLAYS]))
        people.reset("Chen")
        self.assertEqual(people.person("Chen")["choice"]["services"], [])

    def test_faulty_choices(self):
        for values in ({"services": [DATABASE]}, {"services": ["x"]}, {"systems": ["x"]}, {"priorities": ["P9"]}):
            self.assertTrue(self.problems(self.incidents.choose, "Li", **values), values)

    def test_same_rights_in_both_views(self):
        self.start()
        outputs = []
        for view in ("business", "technical"):
            outputs.append(self.run_aco("incident", "1", "--view", view, "--by", "Chen")[1])
            self.graph_area.people.set_own("Chen", view=view)
            self.assertEqual(self.run_aco("incident", "1", "--by", "Chen")[1], outputs[-1])
            self.assertIn("not escalated", self.run_aco("close", "1", "--by", "Chen")[2])
        self.assertNotEqual(*outputs)
        self.assertTrue(all(outputs))

    def test_names_must_be_unique(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.graph_area.people.store.db.execute("INSERT INTO people_person (name, changed_by, changed)"
                                                    " VALUES ('Li', 'x', 'x')")
