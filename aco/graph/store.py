"""The tables of the resource graph."""
import json

from ..pkg.db import Database
from ..pkg.errors import Refused, problem

SCHEMA = """
CREATE TABLE graph_resource (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    domain TEXT NOT NULL,
    criticality TEXT NOT NULL,
    location TEXT,
    content TEXT NOT NULL CHECK (json_valid(content)),
    origin TEXT NOT NULL,
    confidence REAL NOT NULL,
    source TEXT NOT NULL,
    loaded_at TEXT NOT NULL,
    confirmed_by TEXT,
    confirmed_at TEXT
) STRICT;
CREATE TABLE graph_relation (
    source_id TEXT NOT NULL REFERENCES graph_resource (id) DEFERRABLE INITIALLY DEFERRED,
    type TEXT NOT NULL,
    target_id TEXT NOT NULL REFERENCES graph_resource (id) DEFERRABLE INITIALLY DEFERRED,
    origin TEXT NOT NULL,
    confidence REAL NOT NULL,
    source TEXT NOT NULL,
    loaded_at TEXT NOT NULL,
    confirmed_by TEXT,
    confirmed_at TEXT,
    PRIMARY KEY (source_id, type, target_id)
) STRICT;
CREATE TABLE graph_history (
    number INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    change TEXT NOT NULL,
    entry TEXT NOT NULL,
    about TEXT NOT NULL,
    about_other TEXT,
    field TEXT,
    old TEXT,
    new TEXT,
    source TEXT,
    person TEXT NOT NULL
) STRICT;
CREATE TABLE graph_conflict (
    number INTEGER PRIMARY KEY,
    entry TEXT NOT NULL,
    field TEXT NOT NULL,
    current TEXT NOT NULL,
    other TEXT NOT NULL,
    source TEXT NOT NULL,
    found_at TEXT NOT NULL,
    decision TEXT,
    person TEXT,
    decided_at TEXT
) STRICT;
CREATE INDEX graph_history_about ON graph_history (about);
CREATE INDEX graph_history_about_other ON graph_history (about_other);
"""
IN_USE = "(confidence >= ? OR confirmed_at IS NOT NULL)"


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def relation_entry(source_id, kind, target_id):
    return f"{source_id} {kind} {target_id}"


class Store(Database):
    def __init__(self, path, create=False, wait=5.0):
        super().__init__(path, area="graph", version=1, schema=SCHEMA, create=create, wait=wait)

    def resource(self, identifier):
        found = self.rows("SELECT * FROM graph_resource WHERE id = ?", identifier)
        if not found:
            raise Refused(problem("refused.unknown_resource", id=identifier))
        return found[0]

    def record(self, at, change, entry, about, person, about_other=None, field=None, old=None, new=None,
               source=None):
        self.db.execute(
            "INSERT INTO graph_history (at, change, entry, about, about_other, field, old, new, source, person)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (at, change, entry, about, about_other, field, old, new, source, person))
