"""The sample airport, the saved command results, the README and the documents with commands."""
import contextlib
import importlib.util
import json
import os
import re
import shlex
import sqlite3
import time
from unittest import mock

from aco.graph.service import Graph

from .support import CATALOGUE, ROOT, Case, enter, ids

EXPECTED = ROOT / "tests" / "expected"
# To save new results after an intended change: set ACO_SAVE=1, run the tests, and read the differences.
SAVE = bool(os.environ.get("ACO_SAVE"))


class Sample(Case):
    def setUp(self):
        super().setUp()
        self.catalogue = CATALOGUE
        self.airport = self.graph()
        self.airport.load(CATALOGUE / "airport", "airport", "Li")

    def test_size_and_time(self):
        self.assertGreaterEqual(len(self.airport.find()), 300)
        other = Graph(self.folder / "time.db", CATALOGUE, create=True)
        self.addCleanup(other.close)
        enter(self.folder / "time.db")
        start = time.perf_counter()
        other.load(CATALOGUE / "airport", "airport", "Li")
        loaded = time.perf_counter()
        other.impact("mec:power-supply:supply-1")
        self.assertLess(time.perf_counter() - loaded, 1)
        self.assertLess(loaded - start, 1)

    def test_files_match_the_generator(self):
        spec = importlib.util.spec_from_file_location("make_sample", ROOT / "tools" / "make_sample.py")
        generator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(generator)
        with mock.patch.object(generator, "CATALOGUE", self.folder / "made"), mock.patch("builtins.print"):
            generator.main()
        for folder in ("airport", "points", "second-source"):
            made, kept = ({path.name: path.read_text(encoding="utf-8") for path in (base / folder).glob("*.json")}
                          for base in (self.folder / "made", CATALOGUE))
            self.assertEqual(made, kept)

    def test_one_transformer_affects_both_domains_and_services(self):
        result = self.airport.impact("mec:transformer:tr-1a")
        domains = {identifier.split(":")[0] for identifier in ids(result["resources"])}
        self.assertLessEqual({"it", "mec"}, domains)
        self.assertIn("apt:service:flight-displays-east", ids(result["services"]))
        self.assertIn("apt:service:baggage-sorting", ids(result["services"]))

    def test_devices_behind_the_pier_switch(self):
        found = ids(self.airport.impact("it:switch:dist-east")["resources"])
        self.assertEqual(len([item for item in found if item.startswith(("it:display:", "it:access-point:"))]), 20)

    def test_every_name_has_both_languages(self):
        for item in self.airport.find():
            if isinstance(item["name"], dict):
                self.assertEqual(set(item["name"]), {"en", "zh-CN"}, item["id"])
        for definition in (*self.airport.types.resources.values(), *self.airport.types.relations.values()):
            for text in (definition, *definition.get("fields", {}).values()):
                self.assertEqual(set(text["name"]), {"en", "zh-CN"})

    def test_excluded_systems_do_not_appear(self):
        text = "".join(path.read_text(encoding="utf-8").lower() for path in CATALOGUE.rglob("*.json"))
        for word in ("check-in", "值机", "离港", "安检", "departure control", "security screening"):
            self.assertNotIn(word, text)

    def test_second_source_disagrees(self):
        self.airport.load(CATALOGUE / "second-source", "bhs-export", "Wang")
        self.assertEqual([item["field"] for item in self.airport.conflicts()], ["location", "fields.rated_current_a"])

    def test_saved_results(self):
        for name, arguments in (("it-impact", ("impact", "it:database:fids-01")),
                                ("power-impact", ("impact", "mec:circuit:baggage-1")),
                                ("power-causes", ("causes", "mec:chiller:ch-1"))):
            for language in ("en", "zh-CN"):
                self.compare(f"{name}.{language}.txt", self.run_aco(*arguments, "--lang", language))
            self.compare(f"{name}.json", self.run_aco(*arguments, "--json", "--lang", "zh-CN"))

    def test_saved_incident(self):
        self.assertEqual(self.run_aco("run", "configuration-fault")[0], 0)
        for language in ("en", "zh-CN"):
            self.compare(f"incident.{language}.txt", self.run_aco("incident", "1", "--lang", language))
        self.compare("incident.json", self.run_aco("incident", "1", "--json"))

    def test_saved_review(self):
        for command in (("mode", "act", "--by", "Li"), ("run", "configuration-fault"), ("approve", "1", "--by", "Li"),
                        ("continue",), ("accept", "3", "--by", "Li", "--owner", "Wang", "--due", "2099-12-31")):
            self.assertEqual(self.run_aco(*command)[0], 0)
        for language in ("en", "zh-CN"):
            self.compare(f"review.{language}.txt", self.run_aco("review", "1", "--lang", language))
            self.compare(f"action.{language}.txt", self.run_aco("action", "1", "--lang", language))

    def compare(self, name, result):
        code, output, error = result
        self.assertEqual((code, error), (0, ""))
        if SAVE:
            EXPECTED.mkdir(exist_ok=True)
            (EXPECTED / name).write_text(output, encoding="utf-8", newline="\n")
        self.assertEqual(output, (EXPECTED / name).read_text(encoding="utf-8"), name)

    def test_refusal_for_programs(self):
        code, output, _ = self.run_aco("impact", "it:host:none", "--json", "--lang", "zh-CN")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output),
                         {"refused": [{"key": "refused.unknown_resource", "values": {"id": "it:host:none"}}]})


DOCUMENTS = ("README.md", "docs/guide.md", "docs/llm.md", "docs/reference.md")


class Readme(Case):
    """Every command in the README and the documents runs as written, in their order. The simulated week has its own test, so that both can run at the same time."""
    WEEK = ("action 3", "confirm-cause 3 mec:conveyor:cv-t3-003", "approve 3", "condition mec:conveyor:cv-t3-003",
            'finish 4 --note "Bearing replaced" --found drive-bearing-worn --replaced bearing')
    LAST = "confirm-cause 3 mec:conveyor:cv-t3-003"  # two commands follow: approve and continue
    NUMBERS = {"incidents_incident": 3, "actions_proposal": 3}  # later commands name the next numbers

    def setUp(self):
        super().setUp()
        text = "\n".join((ROOT / name).read_text(encoding="utf-8") for name in DOCUMENTS)
        self.commands = re.findall(r"^python -m aco (.+)$", text, re.M)
        self.assertLessEqual({*self.WEEK, "run conveyor-wear"}, set(self.commands))
        self.end = self.commands.index(self.LAST) + 3
        self.assertEqual(self.commands[self.end - 2:self.end], ["approve 3", "continue"])
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(ROOT)

    def run_all(self, commands):
        for command in commands:
            arguments = shlex.split(command)
            if arguments[0] != "lang":
                arguments += ["--db", str(self.database)]
            if arguments[0] in ("equipment", "collect"):
                arguments += ["--minutes", "0"]
            if arguments[0] == "serve":
                arguments += ["--port", "0"]
            with mock.patch("aco.web.service.Web.run"):  # it would wait for Ctrl+C
                code, _, error = self.run_aco(*arguments, own=False)
            self.assertEqual(code, 0, f"{command}\n{error}")

    def query(self, text):
        with contextlib.closing(sqlite3.connect(self.database)) as db, db:
            return db.execute(text).fetchall()

    def check_numbers(self):
        self.assertEqual({name: self.query(f"SELECT max(number) FROM {name}")[0][0] for name in self.NUMBERS}, self.NUMBERS)

    def test_week(self):
        self.run_all(self.commands[:self.end])
        self.check_numbers()
        self.run_all(self.WEEK[-1:])

    def test_all_others(self):
        """A short scenario takes the place of the week, and a copied action that of its proposal."""
        before = [command for command in self.commands[:self.end - 1] if command not in self.WEEK]
        self.run_all("run conveyor-jam" if command == "run conveyor-wear" else command for command in before)
        columns = ", ".join(row[1] for row in self.query("PRAGMA table_info(actions_proposal)") if row[1] != "number")
        self.query(f"INSERT INTO actions_proposal (number, {columns}) SELECT 3, {columns} FROM actions_proposal WHERE number = 2")
        self.check_numbers()
        self.run_all(command for command in self.commands[self.end:] if command not in self.WEEK)
