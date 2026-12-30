"""The tables of the people area. Messages carry the time of their run; everything else the real time."""
import json

from ..pkg.db import Database

PERSON = """
CREATE TABLE people_person (
    name TEXT PRIMARY KEY,
    role TEXT CHECK (role IN ('viewer', 'duty-manager', 'engineer', 'supervisor', 'admin')),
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
# Passwords and sign-ins, for ACO on a server. A password is kept as a salted scrypt hash, a sign-in by the hash of its token.
PASSWORD = """
ALTER TABLE people_person ADD COLUMN password TEXT;
ALTER TABLE people_person ADD COLUMN must_change INTEGER NOT NULL DEFAULT 0 CHECK (must_change IN (0, 1));
"""
ACCESS = PASSWORD + """
CREATE TABLE people_session (
    token TEXT PRIMARY KEY,
    person TEXT NOT NULL REFERENCES people_person (name),
    address TEXT NOT NULL,
    started INTEGER NOT NULL,
    used INTEGER NOT NULL
) STRICT;
CREATE TABLE people_signin (
    number INTEGER PRIMARY KEY,
    at INTEGER NOT NULL,
    name TEXT NOT NULL,
    address TEXT NOT NULL,
    ok INTEGER NOT NULL CHECK (ok IN (0, 1))
) STRICT;
CREATE INDEX people_signin_at ON people_signin (at);
"""
SCHEMA += ACCESS


# The airport view became the business view. A CHECK cannot change, so the table is made again; messages refer to it,
# so their check waits until the end.
EARLIER = PERSON.replace("'viewer', 'duty-manager', 'engineer', 'supervisor', 'admin'", "'admin', 'user', 'viewer'")  # the roles until version 3
NAMED = f"""
PRAGMA defer_foreign_keys = ON;
CREATE TEMP TABLE people_before AS SELECT * FROM people_person;
DROP TABLE people_person;
{PERSON}{PASSWORD}
INSERT INTO people_person SELECT name,
    CASE role WHEN 'duty-officer' THEN 'duty-manager' WHEN 'user' THEN 'supervisor' ELSE role END,
    language, view, choice, changed_by, changed, password, must_change FROM people_before;
DROP TABLE people_before;"""  # 4: other roles; 5: the duty officer became the duty manager, beside viewers
UPGRADES = {2: f"""
PRAGMA defer_foreign_keys = ON;
CREATE TEMP TABLE people_before AS SELECT * FROM people_person;
DROP TABLE people_person;
{EARLIER}
INSERT INTO people_person SELECT name, role, language, CASE view WHEN 'airport' THEN 'business' ELSE view END, choice,
    changed_by, changed FROM people_before;
DROP TABLE people_before;""", 3: ACCESS, 4: NAMED, 5: NAMED}


class Store(Database):
    def __init__(self, path, create=False, wait=5.0):
        super().__init__(path, area="people", version=5, schema=SCHEMA, create=create, wait=wait, upgrades=UPGRADES)

    def people(self):
        """Everyone with a role. A removed person keeps the name without one."""
        return [self._person(row) for row in self.rows(
            "SELECT * FROM people_person WHERE role IS NOT NULL ORDER BY name")]

    def person(self, name):
        found = self.rows("SELECT * FROM people_person WHERE name = ?", name)
        return self._person(found[0]) if found else None

    @staticmethod
    def _person(row):
        found = {**dict(row), "choice": json.loads(row["choice"] or "null")}
        found["password_set"] = found.pop("password", None) is not None  # only the checks of passwords read the hash
        return found

    def password(self, name):
        found = self.rows("SELECT password FROM people_person WHERE name = ? AND role IS NOT NULL", name)
        return found[0]["password"] if found else None

    def update(self, name, **values):
        names = ", ".join(f"{item} = ?" for item in values)
        self.db.execute(f"UPDATE people_person SET {names} WHERE name = ?", (*values.values(), name))
