"""The tables of the actions area. Records of actions only grow. Times are whole seconds since 1970-01-01 UTC."""
import json

from ..pkg.db import Database
from ..pkg.errors import Refused, problem

GROWING = ("proposal", "step", "block", "mode", "request", "alarm", "inspection")


def growing(tables):
    return "".join(f"""
CREATE TRIGGER actions_{table}_{change} BEFORE {change} ON actions_{table}
BEGIN SELECT RAISE(ABORT, 'records of actions are not changed'); END;""" for table in tables
                   for change in ("UPDATE", "DELETE"))


WORK_ORDER = """
CREATE TABLE actions_work_order (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    incident INTEGER,
    action INTEGER REFERENCES actions_proposal (number),
    reason TEXT NOT NULL CHECK (json_valid(reason)),
    steps TEXT NOT NULL CHECK (json_valid(steps)),
    next_check TEXT CHECK (next_check IS NULL OR json_valid(next_check)),
    resource TEXT NOT NULL,
    team TEXT NOT NULL CHECK (json_valid(team)),
    created INTEGER NOT NULL,
    due INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'closed')),
    note TEXT,
    closed_by TEXT,
    closed_at INTEGER
) STRICT;
"""
REPLACED = "ALTER TABLE actions_work_order ADD COLUMN replaced TEXT;"
FAILURE = "ALTER TABLE actions_work_order ADD COLUMN failure TEXT;"
QUIET = "ALTER TABLE actions_work_order ADD COLUMN quiet TEXT;"
# urgent: people have to act now; changes: null or every reason that the order has had, {at, reason}, the oldest first
CHANGES = ("ALTER TABLE actions_work_order ADD COLUMN urgent INTEGER NOT NULL DEFAULT 0;"
           "ALTER TABLE actions_work_order ADD COLUMN changes TEXT;")
REQUEST = """
CREATE TABLE actions_request (
    number INTEGER PRIMARY KEY,
    incident INTEGER NOT NULL,
    runbook TEXT NOT NULL,
    at INTEGER NOT NULL,
    person TEXT NOT NULL
) STRICT;
CREATE TABLE actions_finished (
    run INTEGER PRIMARY KEY
) STRICT;
"""
SAFETY = """
CREATE TABLE actions_alarm (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    area TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('alarm', 'over')),
    at INTEGER NOT NULL,
    recorded TEXT NOT NULL,
    person TEXT,
    note TEXT
) STRICT;
CREATE TABLE actions_inspection (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    resource TEXT NOT NULL,
    at INTEGER NOT NULL,
    recorded TEXT NOT NULL,
    person TEXT NOT NULL,
    note TEXT NOT NULL
) STRICT;
"""
WITHOUT = "CREATE TABLE actions_without (run INTEGER PRIMARY KEY) STRICT;"  # runs in which ACO stays out
# runs that also stop when a person has to confirm a cause; the incidents for which they did, each once
ASK = """
CREATE TABLE actions_ask (run INTEGER PRIMARY KEY) STRICT;
CREATE TABLE actions_asked (
    incident INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    at INTEGER NOT NULL
) STRICT;
"""
# Work orders to check a cause on site. due: when the run stops for the result; told: when that was over, 0 before; result: right,
# other (cause names it) or unknown, None while nobody has stated it.
CHECK = """
CREATE TABLE actions_check (
    work_order INTEGER PRIMARY KEY REFERENCES actions_work_order (number),
    run INTEGER NOT NULL,
    incident INTEGER NOT NULL,
    resource TEXT NOT NULL,
    person TEXT NOT NULL,
    at INTEGER NOT NULL,
    due INTEGER NOT NULL,
    told INTEGER NOT NULL DEFAULT 0,
    result TEXT CHECK (result IN ('right', 'other', 'unknown')),
    cause TEXT
) STRICT;
"""
SUGGESTED = "ALTER TABLE actions_request ADD COLUMN suggested INTEGER NOT NULL DEFAULT 0;"  # by the LLM
# Runbooks that an admin accepted here, beside those of the catalogue: the program does not need to write there.
RUNBOOK = """
CREATE TABLE actions_runbook (
    name TEXT PRIMARY KEY,
    content TEXT NOT NULL CHECK (json_valid(content)),
    person TEXT NOT NULL,
    recorded TEXT NOT NULL
) STRICT;
"""
SCHEMA = """
CREATE TABLE actions_proposal (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    incident INTEGER NOT NULL,
    at INTEGER NOT NULL,
    content TEXT NOT NULL CHECK (json_valid(content))
) STRICT;
CREATE TABLE actions_step (
    number INTEGER PRIMARY KEY,
    action INTEGER NOT NULL REFERENCES actions_proposal (number),
    kind TEXT NOT NULL,
    at INTEGER NOT NULL,
    recorded TEXT NOT NULL,
    person TEXT,
    reason TEXT CHECK (reason IS NULL OR json_valid(reason)),
    result TEXT CHECK (result IS NULL OR json_valid(result)),
    risk TEXT
) STRICT;
CREATE UNIQUE INDEX actions_step_once ON actions_step (action) WHERE kind = 'started';
CREATE INDEX actions_step_action ON actions_step (action, number);
CREATE TABLE actions_block (
    number INTEGER PRIMARY KEY,
    resource TEXT NOT NULL,
    action INTEGER NOT NULL REFERENCES actions_proposal (number),
    state TEXT NOT NULL CHECK (state IN ('blocked', 'cleared')),
    recorded TEXT NOT NULL,
    person TEXT,
    note TEXT
) STRICT;
CREATE TABLE actions_mode (
    number INTEGER PRIMARY KEY,
    mode TEXT NOT NULL CHECK (mode IN ('advice', 'act')),
    recorded TEXT NOT NULL,
    person TEXT NOT NULL
) STRICT;
""" + WORK_ORDER + REPLACED + FAILURE + QUIET + REQUEST + SAFETY + SUGGESTED + WITHOUT + ASK + CHECK + RUNBOOK + CHANGES + growing(GROWING)
UPGRADES = {2: "ALTER TABLE actions_step ADD COLUMN risk TEXT; ALTER TABLE actions_work_order RENAME TO actions_before;"
               + WORK_ORDER + "INSERT INTO actions_work_order SELECT * FROM actions_before; DROP TABLE actions_before;"
               + REQUEST + growing(["request"]),
            3: REPLACED,
            4: FAILURE,
            5: QUIET,
            6: SAFETY + growing(["alarm", "inspection"]),
            7: SUGGESTED,
            8: WITHOUT,
            9: ASK,
            10: CHECK,
            11: RUNBOOK,
            12: CHANGES}


def dump(value):
    return None if value is None else json.dumps(value, ensure_ascii=False, sort_keys=True)


class Store(Database):
    def __init__(self, path, create=False, wait=5.0):
        super().__init__(path, area="actions", version=12, schema=SCHEMA, create=create, wait=wait,
                         upgrades=UPGRADES)

    def add(self, table, **values):
        names, marks = ", ".join(values), ", ".join("?" * len(values))
        return self.db.execute(f"INSERT INTO actions_{table} ({names}) VALUES ({marks})",
                               tuple(values.values())).lastrowid

    def proposals(self, run=None, incident=None, number=None):
        """Every proposal with its state, which is its latest step. A refusal is a record, but no new state."""
        return [{**dict(row), "content": json.loads(row["content"])} for row in self.rows(
            "SELECT *, (SELECT kind FROM actions_step WHERE action = actions_proposal.number AND kind <> 'refused'"
            " ORDER BY number DESC LIMIT 1) AS state FROM actions_proposal WHERE (?1 IS NULL OR run = ?1)"
            " AND (?2 IS NULL OR incident = ?2) AND (?3 IS NULL OR number = ?3) ORDER BY number",
            run, incident, number)]

    def proposal(self, number):
        found = self.proposals(number=number)
        if not found:
            raise Refused(problem("refused.unknown_action", number=str(number)))
        return found[0]

    def steps(self, action):
        return [{**dict(row), "reason": json.loads(row["reason"] or "null"),
                 "result": json.loads(row["result"] or "null"), "risk": json.loads(row["risk"] or "null")} for row in self.rows(
            "SELECT * FROM actions_step WHERE action = ? ORDER BY number", action)]

    def work_orders(self, run=None, number=None, incident=None):
        found = [{**dict(row), **{name: json.loads(row[name] or "null")
                                  for name in ("reason", "steps", "next_check", "team", "failure", "quiet", "changes")}} for row in self.rows(
            "SELECT * FROM actions_work_order WHERE (?1 IS NULL OR run = ?1) AND (?2 IS NULL OR number = ?2)"
            " AND (?3 IS NULL OR incident = ?3) ORDER BY number", run, number, incident)]
        return [{**item, "changes": item["changes"] or [{"at": item["created"], "reason": item["reason"]}]} for item in found]

    def checks(self, run=None, order=None):
        """Checks of a cause on site, with their work orders, the oldest first."""
        return [dict(row) for row in self.rows("SELECT * FROM actions_check WHERE (?1 IS NULL OR run = ?1)"
                                               " AND (?2 IS NULL OR work_order = ?2) ORDER BY work_order", run, order)]

    def runbooks(self):
        """Name -> content of the runbooks that were accepted here, with who accepted them and when."""
        return {row["name"]: {**dict(row), "content": json.loads(row["content"])}
                for row in self.rows("SELECT * FROM actions_runbook ORDER BY name")}

    def requested(self, incident):
        """The newest runbook that a person asked for, or None."""
        found = self.rows("SELECT runbook FROM actions_request WHERE incident = ? ORDER BY number DESC LIMIT 1", incident)
        return found[0]["runbook"] if found else None

    def suggested(self, incident, runbook):
        """Whether the LLM suggested this runbook, which always needs an admin."""
        return bool(self.rows("SELECT 1 FROM actions_request WHERE incident = ? AND runbook = ? AND suggested = 1 LIMIT 1",
                              incident, runbook))

    def blocked(self):
        """Resource -> the action whose undo step failed."""
        found = {}
        for row in self.rows("SELECT resource, action, state FROM actions_block ORDER BY number"):
            if row["state"] == "blocked":
                found[row["resource"]] = row["action"]
            else:
                found.pop(row["resource"], None)
        return found

    def alarms(self, run):
        """Area -> the newest record about its fire alarm."""
        return {row["area"]: dict(row) for row in self.rows(
            "SELECT * FROM actions_alarm WHERE run = ? ORDER BY number", run)}

    def inspections(self, run, resource):
        return [dict(row) for row in self.rows(
            "SELECT * FROM actions_inspection WHERE run = ? AND resource = ? ORDER BY number", run, resource)]

    def mode(self):
        found = self.rows("SELECT * FROM actions_mode ORDER BY number DESC LIMIT 1")
        return dict(found[0]) if found else {"mode": "advice", "person": None, "recorded": None}
