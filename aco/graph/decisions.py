"""What people decide about entries: confirming them, and choosing between sources."""
import json

from ..pkg.errors import Refused, problem
from ..pkg.times import stamp, utc_now
from .checks import check_content, check_location
from .loading import save_content, with_value


def _name(person):
    if not (person or "").strip():
        raise Refused(problem("refused.no_name"))
    return person.strip()


def confirm(store, entry, person, now=None):
    person, at, parts = _name(person), stamp(now or utc_now()), entry.split()
    with store.change():
        if len(parts) == 3:
            changed = store.db.execute(
                "UPDATE graph_relation SET confirmed_by = ?, confirmed_at = ?"
                " WHERE source_id = ? AND type = ? AND target_id = ?", (person, at, *parts)).rowcount
        else:
            changed = store.db.execute("UPDATE graph_resource SET confirmed_by = ?, confirmed_at = ? WHERE id = ?",
                                       (person, at, entry)).rowcount
        if not changed:
            raise Refused(problem("refused.unknown_entry", entry=entry))
        store.record(at, "confirmed", entry, parts[0], person, about_other=parts[2] if len(parts) == 3 else None)


def decide(store, types, number, use_other, person, now=None):
    person, at = _name(person), stamp(now or utc_now())
    with store.change():
        found = store.rows("SELECT * FROM graph_conflict WHERE number = ? AND decision IS NULL", number)
        if not found:
            raise Refused(problem("refused.no_conflict", number=str(number)))
        conflict = found[0]
        if use_other:
            _use_other(store, types, conflict)
        store.db.execute("UPDATE graph_conflict SET decision = ?, person = ?, decided_at = ? WHERE number = ?",
                         ("other" if use_other else "current", person, at, number))
        store.record(at, "decided" if use_other else "kept", conflict["entry"], conflict["entry"], person,
                     field=conflict["field"], old=conflict["current"], new=conflict["other"],
                     source=conflict["source"])


def _use_other(store, types, conflict):
    row = store.resource(conflict["entry"])
    content = with_value(json.loads(row["content"]), conflict["field"], json.loads(conflict["other"]))
    problems = []
    check_content(row["id"], row["type"], types.resources[row["type"]], content, problems)
    present = {found["id"] for found in store.rows("SELECT id FROM graph_resource")}
    check_location(row["id"], content["location"], present, types, problems)
    if problems:
        raise Refused(*problems)
    save_content(store, row["id"], content)
    # Other open conflicts about this field now compare with the new value.
    others = (conflict["entry"], conflict["field"], conflict["number"])
    store.db.execute("UPDATE graph_conflict SET current = ? WHERE entry = ? AND field = ? AND number <> ?"
                     " AND decision IS NULL", (conflict["other"], *others))
    store.db.execute("DELETE FROM graph_conflict WHERE entry = ? AND field = ? AND number <> ?"
                     " AND decision IS NULL AND other = current", others)
