"""The tables of the incidents area. Times are whole seconds since 1970-01-01 UTC."""
import json

from ..pkg.db import Database
from ..pkg.errors import Refused, problem

ADDED = """
CREATE TABLE incidents_watch (
    run INTEGER PRIMARY KEY,
    content TEXT NOT NULL CHECK (json_valid(content))
) STRICT;
CREATE TABLE incidents_failure_mode (
    number INTEGER PRIMARY KEY,
    incident INTEGER NOT NULL REFERENCES incidents_incident (number),
    type TEXT NOT NULL,
    kind TEXT NOT NULL,
    alerts TEXT NOT NULL CHECK (json_valid(alerts)),
    text TEXT NOT NULL CHECK (json_valid(text))
) STRICT;
"""
PRIORITIES = """
CREATE TABLE incidents_event (
    number INTEGER PRIMARY KEY,
    incident INTEGER NOT NULL,
    at INTEGER NOT NULL,
    kind TEXT NOT NULL,
    person TEXT,
    detail TEXT NOT NULL CHECK (json_valid(detail))
) STRICT;
CREATE INDEX incidents_event_incident ON incidents_event (incident);
CREATE TRIGGER incidents_event_update BEFORE UPDATE ON incidents_event
BEGIN SELECT RAISE(ABORT, 'records of incidents are not changed'); END;
CREATE TRIGGER incidents_event_delete BEFORE DELETE ON incidents_event
BEGIN SELECT RAISE(ABORT, 'records of incidents are not changed'); END;
CREATE TABLE incidents_maintenance (
    number INTEGER PRIMARY KEY,
    resources TEXT NOT NULL CHECK (json_valid(resources)),
    since INTEGER NOT NULL,
    until INTEGER NOT NULL,
    note TEXT NOT NULL,
    person TEXT NOT NULL,
    recorded TEXT NOT NULL,
    ended_by TEXT
) STRICT;
CREATE TABLE incidents_availability (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    service TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('before', 'available', 'unavailable', 'unknown')),
    since INTEGER NOT NULL,
    until INTEGER NOT NULL
) STRICT;
CREATE INDEX incidents_availability_run ON incidents_availability (run, service, since);
"""
# priority: the highest so far; why: the rules; told: the priority and safety state that people know of;
# since: when it was opened for the last time; earlier: the closed incident with the same alert
INCIDENT = ("priority TEXT", "why TEXT", "told TEXT", "since INTEGER", "taken_by TEXT", "taken_at INTEGER",
            "escalated INTEGER NOT NULL DEFAULT 0", "again INTEGER NOT NULL DEFAULT 0", "earlier INTEGER")
# behind: silent resources that this alert stands for -> [since, until]; maintenance: number of the announced work
ALERT = ("unstable INTEGER NOT NULL DEFAULT 0", "behind TEXT", "maintenance INTEGER")
WEAR = """
ALTER TABLE incidents_alert ADD COLUMN detail TEXT;
CREATE TABLE incidents_normal (
    run INTEGER NOT NULL,
    resource TEXT NOT NULL,
    metric TEXT NOT NULL,
    since INTEGER NOT NULL,
    until INTEGER NOT NULL,
    fixed INTEGER NOT NULL,
    content TEXT NOT NULL CHECK (json_valid(content)),
    PRIMARY KEY (run, resource, metric, since)
) STRICT;
CREATE TABLE incidents_replacement (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    resource TEXT NOT NULL,
    at INTEGER NOT NULL,
    part TEXT NOT NULL,
    work_order INTEGER NOT NULL,
    person TEXT NOT NULL,
    recorded TEXT NOT NULL
) STRICT;
"""
KNOWLEDGE = """
CREATE TABLE incidents_failure (
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    in_use INTEGER NOT NULL,
    content TEXT NOT NULL CHECK (json_valid(content)),
    person TEXT NOT NULL,
    loaded TEXT NOT NULL,
    PRIMARY KEY (name, version)
) STRICT;
CREATE TABLE incidents_match (
    number INTEGER PRIMARY KEY,
    incident INTEGER NOT NULL REFERENCES incidents_incident (number),
    analysis INTEGER NOT NULL,
    resource TEXT NOT NULL,
    at INTEGER NOT NULL,
    content TEXT NOT NULL CHECK (json_valid(content))
) STRICT;
CREATE INDEX incidents_match_incident ON incidents_match (incident);
CREATE TABLE incidents_finding (
    number INTEGER PRIMARY KEY,
    incident INTEGER NOT NULL REFERENCES incidents_incident (number),
    work_order INTEGER NOT NULL,
    resource TEXT NOT NULL,
    suggested TEXT,
    version INTEGER,
    found TEXT NOT NULL,
    signs TEXT NOT NULL CHECK (json_valid(signs)),
    note TEXT NOT NULL,
    person TEXT NOT NULL,
    at INTEGER NOT NULL,
    recorded TEXT NOT NULL
) STRICT;
"""
# state: out of use because another line replaced it, or in use instead of one; until: when this was undone
USE = """
ALTER TABLE incidents_alert ADD COLUMN ended_by TEXT;
CREATE TABLE incidents_use (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    resource TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('out', 'in')),
    since INTEGER NOT NULL,
    until INTEGER,
    action INTEGER NOT NULL
) STRICT;
CREATE INDEX incidents_use_run ON incidents_use (run, resource);
"""
# Of earlier versions, no longer written: advice before an area became crowded. most: the limit of the area; below: since when the forecast is below it again.
CROWDING = """
CREATE TABLE incidents_crowding (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    area TEXT NOT NULL,
    since INTEGER NOT NULL,
    until INTEGER,
    below INTEGER,
    expected INTEGER NOT NULL,
    highest INTEGER NOT NULL,
    most ANY NOT NULL,
    flights TEXT NOT NULL CHECK (json_valid(flights))
) STRICT;
CREATE INDEX incidents_crowding_run ON incidents_crowding (run, area);
"""
# beside: the open incident from which a second cause was separated.
# Advice before a circuit reaches its limit; highest: in % of it.
SUPPLIES = """
ALTER TABLE incidents_incident ADD COLUMN beside INTEGER;
CREATE TABLE incidents_supply (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    resource TEXT NOT NULL,
    since INTEGER NOT NULL,
    until INTEGER,
    below INTEGER,
    expected INTEGER NOT NULL,
    highest REAL NOT NULL,
    loads TEXT NOT NULL CHECK (json_valid(loads))
) STRICT;
CREATE INDEX incidents_supply_run ON incidents_supply (run, resource);
"""
# Of earlier versions, no longer read: maintenance postponed because of a crowd. held: the crowding advice that it waits for; planned: [since, until] as announced.
# ends: the last time at which the forecast of a crowding advice was above the limit.
POSTPONED = """
ALTER TABLE incidents_maintenance ADD COLUMN held INTEGER;
ALTER TABLE incidents_maintenance ADD COLUMN planned TEXT;
ALTER TABLE incidents_maintenance ADD COLUMN postponed_by TEXT;
ALTER TABLE incidents_crowding ADD COLUMN ends INTEGER;
"""
FIXED = "CREATE TABLE incidents_fixed (run INTEGER PRIMARY KEY) STRICT;"  # runs with fixed limits only
DOUBT = "ALTER TABLE incidents_incident ADD COLUMN doubt TEXT;"  # another cause that the LLM suggested
# How the confirmed cause stood in the ranking when it was confirmed: first, other or outside.
AGREEMENT = ("ALTER TABLE incidents_incident ADD COLUMN cause_agreement TEXT"
             " CHECK (cause_agreement IN ('first', 'other', 'outside'));")
LEARNED = """
CREATE TABLE incidents_learned (
    number INTEGER PRIMARY KEY,
    made TEXT NOT NULL,
    person TEXT NOT NULL,
    content TEXT NOT NULL CHECK (json_valid(content)),
    comparison TEXT NOT NULL CHECK (json_valid(comparison))
) STRICT;
CREATE TABLE incidents_learned_use (
    number INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    version INTEGER REFERENCES incidents_learned (number),
    person TEXT NOT NULL
) STRICT;
"""
SCHEMA = """
CREATE TABLE incidents_incident (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('open', 'merged', 'closed')),
    opened INTEGER NOT NULL,
    first INTEGER NOT NULL,
    latest INTEGER NOT NULL,
    analysis INTEGER,
    window_closed INTEGER NOT NULL DEFAULT 0,
    merged_into INTEGER REFERENCES incidents_incident (number),
    cause TEXT,
    cause_kind TEXT,
    cause_by TEXT,
    cause_at INTEGER,
    closed_by TEXT,
    closed_at INTEGER,
    urgent INTEGER NOT NULL DEFAULT 0,
    recovery TEXT,
""" + ",\n".join(INCIDENT) + """
) STRICT;
CREATE TABLE incidents_alert (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    incident INTEGER REFERENCES incidents_incident (number),
    resource TEXT NOT NULL,
    metric TEXT,
    kind TEXT NOT NULL,
    started INTEGER NOT NULL,
    raised INTEGER NOT NULL,
    latest INTEGER NOT NULL,
    ended INTEGER,
    count INTEGER NOT NULL DEFAULT 1,
    value REAL,
    low REAL,
    high REAL,
    event INTEGER,
    back INTEGER,
""" + ",\n".join(ALERT) + """
) STRICT;
CREATE TABLE incidents_analysis (
    number INTEGER PRIMARY KEY,
    incident INTEGER NOT NULL REFERENCES incidents_incident (number),
    since INTEGER NOT NULL,
    until INTEGER NOT NULL,
    alerts TEXT NOT NULL,
    content TEXT NOT NULL CHECK (json_valid(content))
) STRICT;
CREATE TABLE incidents_evidence (
    analysis INTEGER NOT NULL REFERENCES incidents_analysis (number),
    resource TEXT NOT NULL,
    kind TEXT NOT NULL,
    record TEXT NOT NULL,
    detail TEXT NOT NULL CHECK (json_valid(detail)),
    PRIMARY KEY (analysis, resource, kind, record)
) STRICT;
CREATE INDEX incidents_alert_incident ON incidents_alert (incident);
CREATE INDEX incidents_incident_run ON incidents_incident (run, state);
""" + ADDED + PRIORITIES + WEAR + KNOWLEDGE + USE + CROWDING + SUPPLIES + LEARNED + DOUBT + FIXED + POSTPONED + AGREEMENT
UPGRADES = {2: """
ALTER TABLE incidents_incident ADD COLUMN urgent INTEGER NOT NULL DEFAULT 0;
ALTER TABLE incidents_incident ADD COLUMN recovery TEXT;
ALTER TABLE incidents_alert ADD COLUMN back INTEGER;
""" + ADDED,
            3: "".join(f"ALTER TABLE incidents_incident ADD COLUMN {column};" for column in INCIDENT)
            + "".join(f"ALTER TABLE incidents_alert ADD COLUMN {column};" for column in ALERT) + PRIORITIES,
            4: WEAR,
            5: KNOWLEDGE,
            6: USE,
            7: CROWDING,
            8: SUPPLIES,
            9: LEARNED,
            10: DOUBT,
            11: FIXED,
            12: POSTPONED,
            13: AGREEMENT}


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class Store(Database):
    def __init__(self, path, create=False, wait=5.0):
        super().__init__(path, area="incidents", version=13, schema=SCHEMA, create=create, wait=wait,
                         upgrades=UPGRADES)

    def incident(self, number):
        found = self.rows("SELECT * FROM incidents_incident WHERE number = ?", number)
        if not found:
            raise Refused(problem("refused.unknown_incident", number=str(number)))
        return dict(found[0])

    def open(self, run):
        return [dict(row) for row in self.rows(
            "SELECT * FROM incidents_incident WHERE run = ? AND state = 'open' ORDER BY number", run)]

    def alerts(self, incident):
        return [self._alert(row) for row in self.rows(
            "SELECT * FROM incidents_alert WHERE incident = ? ORDER BY started, number", incident)]

    @staticmethod
    def _alert(row):
        return {**dict(row), "behind": json.loads(row["behind"] or "{}"),
                "detail": json.loads(row["detail"] or "null")}

    def alerts_numbered(self, numbers):
        return [self._alert(row) for row in self.rows(
            "SELECT * FROM incidents_alert WHERE number IN (SELECT value FROM json_each(?)) ORDER BY started, number",
            json.dumps(numbers))]

    def in_use(self, run, state):
        """Resources that were taken out of use, or that replace others at present."""
        return {row["resource"] for row in self.rows(
            "SELECT resource FROM incidents_use WHERE run = ? AND state = ? AND until IS NULL", run, state)}

    def event(self, incident, at, kind, person=None, **detail):
        self.add("event", incident=incident, at=at, kind=kind, person=person, detail=dump(detail))

    def events(self, incident):
        return [{**dict(row), "detail": json.loads(row["detail"])} for row in self.rows(
            "SELECT * FROM incidents_event WHERE incident = ? ORDER BY number", incident)]

    def update(self, table, number, **values):
        names = ", ".join(f"{name} = ?" for name in values)
        self.db.execute(f"UPDATE incidents_{table} SET {names} WHERE number = ?", (*values.values(), number))

    def add(self, table, **values):
        names, marks = ", ".join(values), ", ".join("?" * len(values))
        return self.db.execute(f"INSERT INTO incidents_{table} ({names}) VALUES ({marks})",
                               tuple(values.values())).lastrowid
