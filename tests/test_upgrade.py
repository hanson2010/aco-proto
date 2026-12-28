"""Databases of older versions: before actions existed, before priorities and people existed, and before the business view."""
import sqlite3
from unittest import mock

from aco.assistant.store import Store as AssistantStore
from aco.incidents import store as incidents
from aco.people import store as people

from .support import Airport, Case, enter
from .test_actions import Recovery

OLDER_RUN = """
CREATE TABLE simulation_run (
    run INTEGER PRIMARY KEY, scenario TEXT NOT NULL, seed INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('running', 'finished', 'stopped')), score TEXT) STRICT;
INSERT INTO simulation_run SELECT run, scenario, seed, state, score FROM newer;
DROP TABLE newer;
"""

BEFORE_LINES = """
PRAGMA foreign_keys = OFF;
DROP TABLE incidents_fixed; DROP TABLE actions_without; DROP TABLE actions_ask; DROP TABLE actions_asked; DROP TABLE actions_check;
ALTER TABLE incidents_maintenance DROP COLUMN held; ALTER TABLE incidents_maintenance DROP COLUMN planned;
ALTER TABLE incidents_maintenance DROP COLUMN postponed_by;
ALTER TABLE incidents_incident DROP COLUMN cause_agreement;
DROP TABLE collection_exchange; UPDATE area_version SET version = 1 WHERE area = 'collection';
ALTER TABLE simulation_run DROP COLUMN settings; ALTER TABLE simulation_run DROP COLUMN recorded;
UPDATE area_version SET version = 2 WHERE area = 'simulation';
ALTER TABLE incidents_incident DROP COLUMN doubt; ALTER TABLE actions_request DROP COLUMN suggested;
DROP TABLE incidents_learned_use; DROP TABLE incidents_learned;
DROP TABLE incidents_supply; ALTER TABLE incidents_incident DROP COLUMN beside;
DROP TABLE signals_forecast; DROP TABLE incidents_crowding;
DROP TABLE actions_alarm; DROP TABLE actions_inspection;
DROP TABLE signals_flight_plan; DROP TABLE signals_flight; DROP TABLE signals_flight_change;
ALTER TABLE signals_run DROP COLUMN ended;
UPDATE area_version SET version = 2 WHERE area = 'signals';
DROP TABLE incidents_use; ALTER TABLE incidents_alert DROP COLUMN ended_by; ALTER TABLE actions_work_order DROP COLUMN quiet;
UPDATE area_version SET version = 5 WHERE area = 'incidents';
UPDATE area_version SET version = 4 WHERE area = 'actions';
"""
BEFORE_FAILURES = BEFORE_LINES + """
DROP TABLE incidents_failure; DROP TABLE incidents_match; DROP TABLE incidents_finding;
ALTER TABLE actions_work_order DROP COLUMN failure;
UPDATE area_version SET version = 4 WHERE area = 'incidents';
UPDATE area_version SET version = 3 WHERE area = 'actions';
"""
BEFORE_EQUIPMENT = BEFORE_FAILURES + """
DROP TABLE collection_table; DROP TABLE collection_refusal; DELETE FROM area_version WHERE area = 'collection';
DROP TABLE incidents_normal; DROP TABLE incidents_replacement; ALTER TABLE incidents_alert DROP COLUMN detail;
ALTER TABLE actions_work_order DROP COLUMN replaced;
UPDATE area_version SET version = 3 WHERE area = 'incidents';
UPDATE area_version SET version = 2 WHERE area = 'actions';
"""
BEFORE_PRIORITIES = BEFORE_EQUIPMENT + """
DROP TABLE people_session; DROP TABLE people_signin; DROP TABLE people_message; DROP TABLE people_refusal; DROP TABLE people_person;
DROP TABLE signals_flight_load; ALTER TABLE signals_source DROP COLUMN point;
DROP TABLE incidents_event; DROP TABLE incidents_maintenance; DROP TABLE incidents_availability;
""" + "".join(f"ALTER TABLE incidents_{table} DROP COLUMN {column.split()[0]};" for table, columns in (
    ("incident", incidents.INCIDENT), ("alert", incidents.ALERT)) for column in columns) + """
DROP TABLE actions_request; DROP TABLE actions_finished; ALTER TABLE actions_step DROP COLUMN risk;
DELETE FROM area_version WHERE area = 'people';
UPDATE area_version SET version = 1 WHERE area IN ('signals', 'actions');
UPDATE area_version SET version = 2 WHERE area = 'incidents';
"""


class BeforeEquipment(Recovery):
    def test_everything_is_kept(self):
        self.approved()
        self.reviews.update()

        def content():
            shown = self.incidents.show(1), self.actions.show(1), self.actions.work_orders(), self.reviews.show(1)
            return [*shown, self.graph_area.people.sent(run=1), self.signals.evidence(1, "it:gateway:flight-info", 0, 2**31)]
        before = content()
        self.close_all()
        db = sqlite3.connect(self.database, isolation_level=None)
        db.executescript(BEFORE_LINES)
        db.close()
        self.open()
        self.assertEqual(content(), before)
        self.assertEqual(self.signals.run(1)["ended"], self.signals.run(1)["now"])  # the run had finished
        self.close_all()
        db = sqlite3.connect(self.database, isolation_level=None)
        db.executescript(BEFORE_EQUIPMENT)
        db.close()
        self.open()
        self.assertEqual(content(), before)
        self.assertEqual(self.incidents.condition(1), [])
        self.collection.load("Li")
        self.assertEqual(self.start()["state"], "waiting")


class BeforePriorities(Recovery):
    def test_everything_is_kept_and_nobody_has_a_role(self):
        self.approved()
        self.incidents.close(1, "Li") if self.incidents.show(1)["state"] == "open" else None
        self.reviews.update()
        before = self.incidents.show(1), self.actions.show(1), self.actions.work_orders(), self.reviews.show(1)
        self.close_all()
        db = sqlite3.connect(self.database, isolation_level=None)
        db.executescript(BEFORE_PRIORITIES)
        db.close()
        code, _, error = self.run_aco("incidents")
        self.assertEqual(code, 1, error)
        self.assertEqual(self.run_aco("person", "Li", "--role", "admin")[0], 0)
        self.open()
        people = self.graph_area.people
        self.assertEqual([item["name"] for item in people.list()], ["Li"])
        after = self.incidents.show(1), self.actions.show(1), self.actions.work_orders(), self.reviews.show(1)
        for name in ("alerts", "candidates", "confidence", "trigger", "state", "closed_by", "recovery"):
            self.assertEqual(before[0][name], after[0][name], name)
        for name in ("state", "targets", "rehearsal", "runbook"):
            self.assertEqual(before[1][name], after[1][name], name)
        self.assertEqual(before[2], after[2])
        self.assertEqual(before[3]["result"] if "result" in before[3] else None, after[3].get("result"))
        self.assertIsNone(after[0]["priority"])
        self.assertIsNone(after[1]["risk"])
        for command in (("incidents",), ("incident", "1"), ("action", "1"), ("review", "1"), ("services",), ("noise",)):
            self.assertEqual(self.run_aco(*command)[::2], (0, ""), command)
        self.assertEqual(self.start()["state"], "waiting")
        self.assertEqual(self.incidents.show(2)["priority"], "P0")


class OlderDatabase(Airport):
    def setUp(self):
        super().setUp()
        self.open()
        self.before = self.run_scenario()
        self.close_all()
        db = sqlite3.connect(self.database, isolation_level=None)
        db.executescript(BEFORE_PRIORITIES)
        tables = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
                  if row[0].startswith(("actions_", "reviews_"))]
        db.executescript("PRAGMA foreign_keys = OFF;" + "".join(f"DROP TABLE {name};" for name in tables) + """
            DROP TABLE incidents_watch; DROP TABLE incidents_failure_mode; DROP TABLE simulation_operation;
            ALTER TABLE incidents_incident DROP COLUMN urgent; ALTER TABLE incidents_incident DROP COLUMN recovery;
            ALTER TABLE incidents_alert DROP COLUMN back;
            ALTER TABLE simulation_run RENAME TO newer;""" + OLDER_RUN + """
            DELETE FROM area_version WHERE area IN ('actions', 'reviews');
            UPDATE area_version SET version = 1 WHERE area IN ('incidents', 'simulation');""")
        self.older = self.content(db)
        db.close()

    @staticmethod
    def content(db):
        return list(db.execute("SELECT name, sql FROM sqlite_master ORDER BY name")), \
            list(db.execute("SELECT * FROM area_version ORDER BY area"))

    def test_incidents_are_kept(self):
        enter(self.database)
        self.open()
        after = self.incidents.show(1)
        for name in ("alerts", "candidates", "confidence", "trigger", "state"):
            if name == "alerts":
                self.assertEqual([{**item, "back": None} for item in self.before[name]], after[name])
            else:
                self.assertEqual(self.before[name], after[name])
        self.assertEqual(self.simulation.runs()[0]["right"], True)
        self.incidents.close(1, "Li")
        self.reviews.update()
        self.assertFalse(self.reviews.show(1)["response"]["known"])  # the older run did not store its faults
        self.act()
        self.assertEqual(self.simulation.run("configuration-fault")["state"], "waiting")

    def test_nothing_changes_when_a_step_fails(self):
        broken = {2: incidents.UPGRADES[2] + "INSERT INTO nowhere VALUES (1);"}
        with mock.patch.object(incidents, "UPGRADES", broken):
            self.assertEqual(self.problems(incidents.Store, self.database)[0][0], "refused.bad_database")
        db = sqlite3.connect(self.database)
        self.assertEqual(self.content(db), self.older)
        db.close()

    def test_newer_database(self):
        db = sqlite3.connect(self.database)
        db.execute("UPDATE area_version SET version = 99 WHERE area = 'incidents'")
        db.commit()
        db.close()
        self.assertEqual(self.problems(incidents.Store, self.database)[0][0], "refused.bad_database")


class BeforeBusinessView(Case):
    """The business view was called the airport view."""

    def test_airport_view_becomes_business_view(self):
        for store in (people.Store, AssistantStore):
            store(self.database, create=True).close()
        db = sqlite3.connect(self.database, isolation_level=None)
        db.executescript("DROP TABLE people_session; DROP TABLE people_signin; DROP TABLE people_person;"
                         + people.PERSON.replace("'business'", "'airport'") + """
            INSERT INTO people_person VALUES ('Li', 'admin', NULL, 'airport', NULL, 'Li', '2026-12-01');
            INSERT INTO people_person VALUES ('Wang', 'user', NULL, 'technical', NULL, 'Li', '2026-12-01');
            INSERT INTO people_message VALUES (1, 'Li', 1, NULL, 'new', 0, '{}', NULL, NULL);
            INSERT INTO assistant_draft (number, use, kind, content) VALUES (1, 1, 'report', '{"view": "airport", "since": "x"}');
            UPDATE area_version SET version = 1 WHERE area IN ('people', 'assistant');""")
        db.close()
        for store in (people.Store, AssistantStore):
            store(self.database).close()
        db = sqlite3.connect(self.database)
        self.assertEqual(db.execute("SELECT name, view FROM people_person ORDER BY name").fetchall(),
                         [("Li", "business"), ("Wang", "technical")])
        self.assertEqual(db.execute("SELECT person FROM people_message").fetchall(), [("Li",)])
        self.assertEqual(db.execute("SELECT json_extract(content, '$.view') FROM assistant_draft").fetchall(), [("business",)])
        self.assertEqual(db.execute("SELECT area, version FROM area_version WHERE area IN ('people', 'assistant') ORDER BY area").fetchall(),
                         [("assistant", 2), ("people", 3)])
        db.close()
        with people.Store(self.database) as store:
            store.update("Wang", view="business")
            with self.assertRaises(sqlite3.IntegrityError):
                store.update("Wang", view="airport")
            with self.assertRaises(sqlite3.IntegrityError):
                store.db.execute("INSERT INTO people_message VALUES (2, 'Nobody', 1, NULL, 'new', 0, '{}', NULL, NULL)")
