"""The tables of the reviews area. The text of a review is not stored: it is built from the records."""
import json

from ..pkg.db import Database
from ..pkg.errors import Refused, problem

SCHEMA = """
CREATE TABLE reviews_reviewed (
    incident INTEGER PRIMARY KEY,
    run INTEGER NOT NULL
) STRICT;
CREATE TABLE reviews_record (
    number INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    type TEXT NOT NULL,
    cause TEXT NOT NULL,
    setting TEXT,
    confirmed INTEGER NOT NULL,
    text TEXT NOT NULL CHECK (json_valid(text)),
    state TEXT NOT NULL DEFAULT 'proposed' CHECK (state IN ('proposed', 'accepted', 'declined')),
    declined_before INTEGER REFERENCES reviews_record (number),
    person TEXT,
    decided TEXT,
    reason TEXT
) STRICT;
CREATE TABLE reviews_reference (
    record INTEGER NOT NULL REFERENCES reviews_record (number),
    incident INTEGER NOT NULL REFERENCES reviews_reviewed (incident),
    PRIMARY KEY (record, incident)
) STRICT;
CREATE TABLE reviews_follow_up (
    number INTEGER PRIMARY KEY,
    record INTEGER NOT NULL UNIQUE REFERENCES reviews_record (number),
    incident INTEGER NOT NULL REFERENCES reviews_reviewed (incident),
    owner TEXT,
    due TEXT,
    state TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'done')),
    person TEXT NOT NULL,
    changed TEXT NOT NULL
) STRICT;
"""

KEPT = "ALTER TABLE reviews_record ADD COLUMN kept INTEGER;"  # the newest repeat after which an admin kept the record

# What the same run without actions by ACO showed. content: null when it could not be calculated; recorded: that of the run
TWIN = """
CREATE TABLE reviews_twin (
    run INTEGER PRIMARY KEY,
    recorded TEXT NOT NULL,
    content TEXT NOT NULL CHECK (json_valid(content))
) STRICT;
"""


class Store(Database):
    def __init__(self, path, create=False, wait=5.0):
        super().__init__(path, area="reviews", version=3, schema=SCHEMA + KEPT + TWIN, create=create, wait=wait,
                         upgrades={2: KEPT, 3: TWIN})

    def add(self, table, **values):
        names, marks = ", ".join(values), ", ".join("?" * len(values))
        return self.db.execute(f"INSERT INTO reviews_{table} ({names}) VALUES ({marks})",
                               tuple(values.values())).lastrowid

    def update(self, table, number, **values):
        names = ", ".join(f"{name} = ?" for name in values)
        self.db.execute(f"UPDATE reviews_{table} SET {names} WHERE number = ?", (*values.values(), number))

    def keep_twin(self, run, recorded, content):
        with self.change():
            self.db.execute("INSERT OR REPLACE INTO reviews_twin VALUES (?, ?, ?)", (run, recorded, json.dumps(content)))

    def twins(self):
        """(run, when it was recorded) -> what its counterpart without actions showed, or None."""
        return {(row["run"], row["recorded"]): json.loads(row["content"]) for row in self.rows("SELECT * FROM reviews_twin")}

    def reviewed(self, incident=None):
        return [dict(row) for row in self.rows(
            "SELECT * FROM reviews_reviewed WHERE ?1 IS NULL OR incident = ?1 ORDER BY incident", incident)]

    def records(self, incident=None, number=None):
        """Preventive records with every incident that they refer to."""
        return [{**dict(row), "text": json.loads(row["text"]), "confirmed": bool(row["confirmed"]),
                 "incidents": json.loads(row["incidents"])} for row in self.rows(
            "SELECT *, (SELECT json_group_array(incident) FROM (SELECT incident FROM reviews_reference"
            " WHERE record = reviews_record.number ORDER BY incident)) AS incidents FROM reviews_record"
            " WHERE (?1 IS NULL OR number IN (SELECT record FROM reviews_reference WHERE incident = ?1))"
            " AND (?2 IS NULL OR number = ?2) ORDER BY number", incident, number)]

    def record(self, number):
        found = self.records(number=number)
        if not found:
            raise Refused(problem("refused.unknown_record", number=str(number)))
        return found[0]

    def follow_ups(self, incident=None, number=None):
        return [{**dict(row), "text": json.loads(row["text"])} for row in self.rows(
            "SELECT reviews_follow_up.*, kind, text, reviews_record.state AS record_state FROM reviews_follow_up JOIN reviews_record"
            " ON reviews_record.number = record WHERE (?1 IS NULL OR record IN"
            " (SELECT record FROM reviews_reference WHERE incident = ?1))"
            " AND (?2 IS NULL OR reviews_follow_up.number = ?2) ORDER BY reviews_follow_up.number", incident, number)]
