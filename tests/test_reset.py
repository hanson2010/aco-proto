"""Going back to the state before the first run."""
import contextlib
import json
import sqlite3
from unittest import mock

from aco import reset
from aco.collection.store import Buffer

from .support import Airport


class Reset(Airport):
    def setUp(self):
        super().setUp()
        self.open()
        self.collection.load("Li")
        self.incidents.load_failures("Li")

    def content(self, path=None):
        """Every table with its rows, and the triggers."""
        with contextlib.closing(sqlite3.connect(path or self.database)) as db:
            names = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
            return ({name: db.execute(f"SELECT * FROM {name}").fetchall() for name in names},
                    sorted(db.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger'")))

    def test_every_table_is_decided(self):
        self.run_aco("drafts")  # makes the tables of the assistant
        self.assertEqual(sorted(reset.REMOVED + reset.KEPT), sorted(self.content()[0]))

    def test_back_to_the_beginning(self):
        self.run_aco("drafts")
        before = self.content()
        self.act()
        first = self.run_scenario()
        buffer = self.database.with_name(f"{self.database.stem}-buffer.db")
        with Buffer(buffer) as waiting:
            waiting.keep(1, [{"at": 1, "resource": "a", "metric": "b", "value": 1, "unit": "", "quality": "good"}], 0)
        self.simulation._set(1, state="finished")  # it waited for an approval
        used = self.content()
        self.close_all()
        code, output, _ = self.run_aco("reset", "--json", "--by", "Li")
        found = json.loads(output)
        self.assertEqual((code, found["runs"]), (0, 1))
        self.assertEqual(self.content(), before)
        self.assertEqual(self.content(found["copy"]), used)
        with Buffer(buffer) as one, Buffer(found["copy"].replace(".db", "-buffer.db")) as other:
            self.assertEqual((one.runs(), other.runs()), ([], [1]))
        self.open()
        self.assertEqual(self.actions.mode()["mode"], "advice")
        self.act()
        again = self.run_scenario()
        self.assertEqual((again["number"], again["run"], again["cause"]), (first["number"], first["run"], first["cause"]))

    def test_refused(self):
        run = self.signals.start_run(0)
        self.simulation.store.db.execute("INSERT INTO simulation_run (run, scenario, seed, state) VALUES (?, 'a', 1, 'running')", (run,))
        before = self.content()
        self.assertIn("is active", self.run_aco("reset", "--by", "Li")[2])
        self.assertEqual(self.content(), before)
        self.assertEqual(self.run_aco("reset", "--by", "Chen")[0], 1)
        with mock.patch.object(reset, "_free", return_value=self.folder / "none" / "copy.db"):
            self.assertIn("nothing was removed", self.run_aco("reset", "--force", "--by", "Li")[2])
        self.assertEqual(self.content()[0]["simulation_run"], before[0]["simulation_run"])
        self.assertEqual(list(self.database.parent.glob("*before-reset*")), [])
        self.assertEqual(self.run_aco("reset", "--force", "--by", "Li")[0], 0)
        self.assertEqual(self.content()[0]["simulation_run"], [])

    def test_copies_do_not_replace_each_other(self):
        with mock.patch("aco.reset.time.strftime", return_value="X"):
            names = {json.loads(self.run_aco("reset", "--json", "--by", "Li")[1])["copy"] for _ in range(3)}
        self.assertEqual(len(names), 3)
