"""The command that takes a database back to the state before its first run. It concerns the tables of all areas."""
import contextlib
import sqlite3
import time
from pathlib import Path

from .people.service import People
from .pkg import cli
from .pkg.errors import Refused, problem

# Every table belongs to one of the two groups.
REMOVED = ("actions_alarm", "actions_ask", "actions_asked", "actions_check", "actions_block", "actions_finished", "actions_inspection", "actions_mode", "actions_proposal",
           "actions_request", "actions_step", "actions_without", "actions_work_order", "assistant_draft", "assistant_use", "collection_exchange",
           "incidents_alert", "incidents_analysis", "incidents_availability", "incidents_crowding", "incidents_event",
           "incidents_evidence", "incidents_failure_mode", "incidents_finding", "incidents_fixed", "incidents_incident",
           "incidents_maintenance", "incidents_match", "incidents_normal", "incidents_replacement", "incidents_supply",
           "incidents_use", "incidents_watch", "people_message", "reviews_follow_up", "reviews_record", "reviews_reference",
           "reviews_reviewed", "reviews_twin", "signals_event", "signals_flight", "signals_flight_change", "signals_flight_load",
           "signals_flight_plan", "signals_forecast", "signals_kept", "signals_outage", "signals_point",
           "signals_quarantine", "signals_reading", "signals_run", "signals_source", "simulation_operation",
           "simulation_run")
KEPT = ("area_version", "actions_runbook", "assistant_document", "assistant_switch", "collection_refusal", "collection_table", "graph_conflict",
        "graph_history", "graph_relation", "graph_resource", "incidents_failure", "incidents_learned",
        "incidents_learned_use", "people_person", "people_refusal", "people_session", "people_signin")


def add_commands(commands, common, t):
    cli.add_command(commands, common, t, "reset", run).add_argument("--force", action="store_true", help=t("help.reset_force"))


def run(options, screen):
    with People(options.db) as people:
        people.need(options.by, "manage", "reset")
    found = reset(Path(options.db), options.force)
    if screen.as_json:
        screen.data(found)
        return
    screen.text("reset.done", count=found["runs"])
    screen.text("reset.copy", file=found["copy"])


def reset(path, force=False):
    """Copies the database, then removes all that came from runs, or nothing. force: although a run seems to be active."""
    buffer = path.with_name(f"{path.stem}-buffer.db")  # readings that still wait to be delivered to one of the runs
    with contextlib.closing(_open(path)) as db:
        try:
            db.execute("BEGIN IMMEDIATE")  # from now on nobody else can change anything
            active = [row[0] for row in db.execute("SELECT run FROM simulation_run WHERE state = 'running' ORDER BY run")] \
                if "simulation_run" in _names(db) else []
            if active and not force:
                raise Refused(problem("refused.reset_active", run=str(active[0])))
            copy = _free(path)
            _copy(path, copy)
            if buffer.exists():
                _copy(buffer, copy.with_name(f"{copy.stem}-buffer.db"))
            runs = db.execute("SELECT count(*) FROM signals_run").fetchone()[0] if "signals_run" in _names(db) else 0
            _clear(db, REMOVED)
            db.execute("COMMIT")
        except sqlite3.OperationalError:
            raise Refused(problem("refused.busy")) from None
        with contextlib.suppress(sqlite3.OperationalError):  # only makes the file smaller
            db.execute("VACUUM")
    if buffer.exists():
        with contextlib.closing(_open(buffer)) as db:
            _clear(db, ("buffer_reading",))
    return {"runs": runs, "copy": str(copy)}


def _open(path):
    return sqlite3.connect(path, timeout=5, isolation_level=None)  # without a check of references, so that any order is right


def _names(db, kind="table"):
    return {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = ?", (kind,))}


def _clear(db, tables):
    """Some tables have triggers that protect their records. They are the same afterwards."""
    tables = _names(db) & set(tables)
    triggers = [row for row in db.execute("SELECT name, tbl_name, sql FROM sqlite_master WHERE type = 'trigger'").fetchall()
                if row[1] in tables]
    for name, _, _ in triggers:
        db.execute(f"DROP TRIGGER {name}")
    for name in sorted(tables):
        db.execute(f"DELETE FROM {name}")
    for _, _, text in triggers:
        db.execute(text)


def _free(path):
    """A name for the copy that nothing uses yet."""
    name, number = f"{path.stem}-before-reset-{time.strftime('%Y%m%d-%H%M%S')}", 1
    while (found := path.with_name(f"{name}{f'-{number}' if number > 1 else ''}.db")).exists():
        number += 1
    return found


def _copy(source, target):
    try:
        with contextlib.closing(_open(source)) as one, contextlib.closing(_open(target)) as other:
            one.backup(other)
    except sqlite3.Error:
        with contextlib.suppress(OSError):
            target.unlink(missing_ok=True)
        raise Refused(problem("refused.reset_copy", file=str(target))) from None
