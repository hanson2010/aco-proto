"""The sample airport, the saved command results, the README and the documents with commands."""
import contextlib
import io
import importlib.util
import json
import os
import re
import shlex
import shutil
import sqlite3
import time
from unittest import mock

from aco.collection.network import Inbox
from aco.graph.service import Graph
from aco.pkg import cli

from .support import CATALOGUE, ROOT, THIS_COMPUTER, Case, enter, ids, slow
from .test_equipment_scenarios import BELTS

EXPECTED = ROOT / "tests" / "expected"
# To save new results after an intended change: set ACO_SAVE=1, run the tests, and read the differences.
SAVE = bool(os.environ.get("ACO_SAVE"))


def free_inbox(address):
    """Other tests that run at the same time may use the address in the files."""
    return Inbox((address[0], 0))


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
        self.assertEqual(*((base / "systems.json").read_text(encoding="utf-8") for base in (self.folder / "made", CATALOGUE)))
        for folder in ("airport", "points", "second-source"):
            made, kept = ({path.name: path.read_text(encoding="utf-8") for path in (base / folder).glob("*.json")}
                          for base in (self.folder / "made", CATALOGUE))
            self.assertEqual(made, kept)
        self.assertEqual(*((base / "plans.json").read_text(encoding="utf-8") for base in (self.folder / "made", CATALOGUE)))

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
        for word in ("check-in", "值机", "离港", "departure control"):
            self.assertNotIn(word, text)
        for folder in ("scenarios", "faults", "failures", "runbooks", "documents"):  # of security screening only the state of its cameras is read
            text = "".join(path.read_text(encoding="utf-8").lower() for path in (CATALOGUE / folder).iterdir() if path.name != "camera-offline.json")
            for word in ("安检", "screening"):
                self.assertNotIn(word, text)
        self.assertEqual({item["type"] for item in self.airport.find(system="security-screening")}, {"camera", "video-recorder"})

    def test_every_device_has_a_system(self):
        owned = {item["id"]: item["system"] for item in self.airport.find()}
        self.assertEqual([name for name, system in owned.items() if (system is None) != name.startswith("apt:")], [])
        self.assertEqual(set(owned.values()) - {None}, set(self.airport.types.systems))
        self.assertTrue(all(set(name) == {"en", "zh-CN"} for name in self.airport.types.systems.values()))
        self.assertEqual({owned[item["id"]] for item in self.airport.find(kind="camera")},
                         {"video-surveillance", "perimeter-alarm", "security-screening", "panoramic-surveillance"})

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
        for command in (("mode", "act", "--by", "Li"), ("run", "configuration-fault"), ("approve", "1", "--by", "Zhao"),
                        ("continue",), ("accept", "3", "--by", "Zhao", "--owner", "Wang", "--due", "2099-12-31")):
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


DOCUMENTS = ("README.md", "docs/guide.md", "docs/protocols.md", "docs/llm.md", "docs/reference.md")


class Readme(Case):
    """Every command in the README and the documents runs as written, in their order. The tests share the commands, so that they can run at
    the same time. Each begins with the first commands of the documents."""
    WEEK = ("action 3", "confirm-cause 3 mec:conveyor:cv-t3-003", "approve 3", "condition mec:conveyor:cv-t3-003",
            'finish 3 --note "Bearing replaced" --found drive-bearing-worn --replaced bearing')
    WEAR, SAFETY, REST = "run conveyor-wear", "run voltage-dip", "run cooling-day"  # where the parts begin
    NUMBERS = {WEAR: (2, 2), SAFETY: (3, 3), REST: (7, 5)}  # last incident and action before: later commands name the next ones
    TABLES = ("incidents_incident", "actions_proposal")

    def setUp(self):
        super().setUp()
        text = "\n".join((ROOT / name).read_text(encoding="utf-8") for name in DOCUMENTS)
        self.commands = re.findall(r"^python -m aco (.+)$", text, re.M)
        self.assertLessEqual({*self.WEEK, *self.NUMBERS}, set(self.commands))
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(ROOT)

    def part(self, since=None, until=None):
        """The commands from one to before another."""
        return self.commands[since and self.commands.index(since):until and self.commands.index(until)]

    def run_all(self, commands):
        for command in commands:
            arguments = shlex.split(command)
            if arguments[0] != "lang":
                arguments += ["--db", str(self.database)]
            if arguments[0] in ("equipment", "collect"):
                arguments += ["--minutes", "0"]
            if arguments[0] == "serve":
                arguments += ["--port", "0"]
            with (mock.patch("aco.web.service.Web.run"),  # it would wait for Ctrl+C
                  mock.patch("sys.stdin", io.StringIO("a password from the README\n")),  # aco password reads it
                  mock.patch("aco.collection.service.Inbox", free_inbox)):
                code, _, error = self.run_aco(*arguments, own=False)
            self.assertEqual(code, 0, f"{command}\n{error}")

    def numbers(self):
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            return tuple(db.execute(f"SELECT max(number) FROM {table}").fetchone()[0] for table in self.TABLES)

    def begin(self, command):
        """The first commands, and copies of an incident and an action in the place of those that the parts between make."""
        self.run_all(self.part(until=self.WEAR))
        self.copy_up_to(command)

    def copy_up_to(self, command):
        with contextlib.closing(sqlite3.connect(self.database)) as db, db:
            for table, wanted, last in zip(self.TABLES, self.NUMBERS[command], self.numbers()):
                columns = [row[1] for row in db.execute(f"PRAGMA table_info({table})") if row[1] != "number"]
                # A copied incident has no alerts, like one that was merged into another.
                values = [{"state": "'merged'", "merged_into": last}.get(name, name) if "merged_into" in columns else name for name in columns]
                for number in range(last + 1, wanted + 1):
                    db.execute(f"INSERT INTO {table} (number, {', '.join(columns)})"
                               f" SELECT {number}, {', '.join(map(str, values))} FROM {table} WHERE number = {last}")
        self.assertEqual(self.numbers(), self.NUMBERS[command])

    @slow
    def test_week(self):
        """With fewer readings, as in the other tests of wear."""
        shutil.rmtree(self.catalogue)
        shutil.copytree(CATALOGUE, self.catalogue, ignore=THIS_COMPUTER)
        self.fewer_readings(BELTS)
        commands = self.part(until=self.SAFETY)
        end = commands.index("approve 3") + 2
        self.assertEqual(commands[end - 1], "continue")
        with mock.patch.object(cli, "ROOT", self.folder):  # the catalogue with fewer readings
            self.run_all([*commands[:end], self.WEEK[-1]])
        self.assertEqual(self.numbers(), self.NUMBERS[self.SAFETY])

    @slow
    def test_until_learning(self):
        """A short scenario takes the place of the week."""
        self.begin(self.WEAR)
        commands = [command for command in self.part(self.WEAR, self.SAFETY) if command not in self.WEEK]
        commands.remove("continue")  # it belongs to the week
        self.run_all("run conveyor-jam" if command == self.WEAR else command for command in commands)
        self.copy_up_to(self.SAFETY)

    @slow
    def test_safety(self):
        self.begin(self.SAFETY)
        self.run_all(command for command in self.part(self.SAFETY, self.REST) if command not in self.WEEK)
        self.assertEqual(self.numbers(), self.NUMBERS[self.REST])

    @slow
    def test_rest(self):
        self.begin(self.REST)
        self.run_all(self.part(self.REST))
