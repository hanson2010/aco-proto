"""The tables of the people area. Messages carry the time of their run; everything else the real time."""
import json

from ..pkg.db import Database

PERSON = """
CREATE TABLE people_person (
    name TEXT PRIMARY KEY,
    role TEXT CHECK (role IN ('admin', 'user', 'viewer')),
    language TEXT,
    view TEXT NOT NULL DEFAULT 'technical' CHECK (view IN ('business', 'technical')),
    choice TEXT CHECK (choice IS NULL OR json_valid(choice)),
    changed_by TEXT NOT NULL,
    changed TEXT NOT NULL
) STRICT;
"""
SCHEMA = PERSON + """
CREATE TABLE people_message (
    number INTEGER PRIMARY KEY,
    person TEXT NOT NULL REFERENCES people_person (name),
    run INTEGER NOT NULL,
    incident INTEGER,
    reason TEXT NOT NULL,
    at INTEGER NOT NULL,
    text TEXT NOT NULL CHECK (json_valid(text)),
    language TEXT,
    read TEXT,
    UNIQUE (person, run, reason)
) STRICT;
CREATE TABLE people_refusal (
    number INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    person TEXT NOT NULL,
    request TEXT NOT NULL,
    about TEXT
) STRICT;
CREATE INDEX people_message_incident ON people_message (incident);
"""


# The airport view became the business view. A CHECK cannot change, so the table is made again; messages refer to it,
# so their check waits until the end.
UPGRADES = {2: f"""
PRAGMA defer_foreign_keys = ON;
CREATE TEMP TABLE people_before AS SELECT * FROM people_person;
DROP TABLE people_person;
{PERSON}
INSERT INTO people_person SELECT name, role, language, CASE view WHEN 'airport' THEN 'business' ELSE view END, choice,
    changed_by, changed FROM people_before;
DROP TABLE people_before;"""}


class Store(Database):
    def __init__(self, path, create=False, wait=5.0):
        super().__init__(path, area="people", version=2, schema=SCHEMA, create=create, wait=wait, upgrades=UPGRADES)

    def people(self):
        """Everyone with a role. A removed person keeps the name without one."""
        return [self._person(row) for row in self.rows(
            "SELECT * FROM people_person WHERE role IS NOT NULL ORDER BY name")]

    def person(self, name):
        found = self.rows("SELECT * FROM people_person WHERE name = ?", name)
        return self._person(found[0]) if found else None

    @staticmethod
    def _person(row):
        return {**dict(row), "choice": json.loads(row["choice"] or "null")}

    def update(self, name, **values):
        names = ", ".join(f"{item} = ?" for item in values)
        self.db.execute(f"UPDATE people_person SET {names} WHERE name = ?", (*values.values(), name))
