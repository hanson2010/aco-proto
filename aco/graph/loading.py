"""Reads catalogue files and writes the differences in one transaction."""
import json
from collections import Counter
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import read_json
from ..pkg.times import stamp, utc_now
from .checks import COMMON, check_together, read_relation, read_resource
from .store import dump, relation_entry


def load(store, types, folder, source, person, now=None, check=False):
    """Returns the number of added, changed, removed and unchanged entries."""
    if not (person or "").strip() or not (source or "").strip():
        raise Refused(problem("refused.no_name"))
    problems = []
    resources, relations = read_folder(Path(folder), types, problems)
    with store.change(keep=not check):
        check_together(store, types, resources, relations, source, problems)
        if problems:
            raise Refused(*problems)
        writer = Writer(store, source, person, stamp(now or utc_now()))
        writer.resources(resources)
        writer.relations(relations)
        count = dict(writer.count)
        count["conflicts"] = store.rows("SELECT count(*) FROM graph_conflict WHERE decision IS NULL")[0][0]
        limit = types.settings["confidence_limit"]
        count["pending"] = sum(
            store.rows(f"SELECT count(*) FROM {table} WHERE confidence < ? AND confirmed_at IS NULL", limit)[0][0]
            for table in ("graph_resource", "graph_relation"))
    return count


def read_folder(folder, types, problems):
    paths = sorted(folder.glob("*.json"))
    if not paths:
        raise Refused(problem("refused.no_files", folder=str(folder)))
    resources, relations = {}, {}
    for path in paths:
        content = read_json(path, problems)
        if content is None:
            continue
        if (not isinstance(content, dict) or not set(content) <= {"resources", "relations"}
                or not all(isinstance(entries, list) for entries in content.values())):
            problems.append(problem("refused.bad_structure", file=path.name))
            continue
        for item in content.get("resources", []):
            record = read_resource(item, types, problems)
            if record and record["id"] in resources:
                problems.append(problem("refused.duplicate", entry=record["id"]))
            elif record:
                resources[record["id"]] = record
        for item in content.get("relations", []):
            record = read_relation(item, types, problems)
            if record and record["key"] in relations:
                problems.append(problem("refused.duplicate", entry=relation_entry(*record["key"])))
            elif record:
                relations[record["key"]] = record
    return resources, relations


def flat(content):
    """Each value on which sources can disagree, under its field name."""
    values = {name: content.get(name) for name in COMMON}
    values.update({f"fields.{name}": value for name, value in content["fields"].items()})
    return values


def with_value(content, field, value):
    changed = {**content, "fields": dict(content["fields"])}
    if not field.startswith("fields."):
        changed[field] = value
    elif value is None:
        changed["fields"].pop(field.removeprefix("fields."), None)
    else:
        changed["fields"][field.removeprefix("fields.")] = value
    return changed


def save_content(store, identifier, content):
    store.db.execute("UPDATE graph_resource SET criticality = ?, location = ?, content = ? WHERE id = ?",
                     (content["criticality"], content["location"], dump(content), identifier))


class Writer:
    """Writes the entries of one source and records each difference."""

    def __init__(self, store, source, person, at):
        self.store, self.source, self.person, self.at = store, source, person, at
        self.count = Counter(added=0, changed=0, removed=0, unchanged=0)

    def resources(self, resources):
        stored = {row["id"]: row for row in self.store.rows("SELECT * FROM graph_resource")}
        for identifier, record in resources.items():
            row = stored.get(identifier)
            if row is None:
                self._add_resource(identifier, record)
            elif row["source"] == self.source:
                self._update_own(row, record)
            else:
                self._compare_other(row, record)
                self.count["unchanged"] += 1
        for identifier, row in stored.items():
            if row["source"] == self.source and identifier not in resources:
                self.store.db.execute("DELETE FROM graph_resource WHERE id = ?", (identifier,))
                self.store.db.execute("DELETE FROM graph_conflict WHERE entry = ? AND decision IS NULL", (identifier,))
                self._record_resource("removed", identifier)

    def _add_resource(self, identifier, record):
        content = record["content"]
        self.store.db.execute(
            "INSERT INTO graph_resource (id, type, domain, criticality, location, content, origin, confidence, source,"
            " loaded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (identifier, record["type"], record["domain"], content["criticality"], content["location"],
             dump(content), record["origin"], record["confidence"], self.source, self.at))
        self._record_resource("added", identifier)

    def _record_resource(self, change, identifier):
        self.store.record(self.at, change, identifier, identifier, self.person, source=self.source)
        self.count[change] += 1

    def _update_own(self, row, record):
        identifier, content = row["id"], json.loads(row["content"])
        before, after = flat(content), flat(record["content"])
        changes = []
        for field in sorted(before.keys() | after.keys()):
            old, new = before.get(field), after.get(field)
            if old == new or self._decided_against(identifier, field, new, old):
                continue
            content = with_value(content, field, new)
            changes.append((field, old, new))
            self.store.db.execute("UPDATE graph_conflict SET current = ? WHERE entry = ? AND field = ? AND decision IS NULL",
                                  (dump(new), identifier, field))
            self.store.db.execute("DELETE FROM graph_conflict WHERE entry = ? AND field = ? AND decision IS NULL"
                                  " AND other = current", (identifier, field))
        changes += [(name, row[name], record[name]) for name in ("origin", "confidence") if row[name] != record[name]]
        if not changes:
            self.count["unchanged"] += 1
            return
        save_content(self.store, identifier, content)
        # A changed entry has to be confirmed again; this only matters while its confidence is low.
        self.store.db.execute("UPDATE graph_resource SET origin = ?, confidence = ?, confirmed_by = NULL,"
                              " confirmed_at = NULL, loaded_at = ? WHERE id = ?",
                              (record["origin"], record["confidence"], self.at, identifier))
        for field, old, new in changes:
            self.store.record(self.at, "changed", identifier, identifier, self.person, field=field, old=dump(old),
                              new=dump(new), source=self.source)
        self.count["changed"] += 1

    def _decided_against(self, identifier, field, own, in_use):
        """Whether a person chose another source's value over this one."""
        return bool(self.store.rows(
            "SELECT 1 FROM graph_conflict WHERE entry = ? AND field = ? AND decision = 'other' AND current = ?"
            " AND other = ?", identifier, field, dump(own), dump(in_use)))

    def _compare_other(self, row, record):
        identifier, current = row["id"], flat(json.loads(row["content"]))
        for field, value in flat(record["content"]).items():
            if value is None or (field == "tags" and not value):
                value = current.get(field)  # this source says nothing about the field
            mine, other = dump(current.get(field)), dump(value)
            # Keep only a conflict about the value that this source states now.
            self.store.db.execute("DELETE FROM graph_conflict WHERE entry = ? AND field = ? AND source = ?"
                                  " AND decision IS NULL AND (other <> ? OR other = ?)",
                                  (identifier, field, self.source, other, mine))
            if other != mine and not self.store.rows(
                    "SELECT 1 FROM graph_conflict WHERE entry = ? AND field = ? AND source = ? AND other = ?"
                    " AND current = ?", identifier, field, self.source, other, mine):
                self.store.db.execute("INSERT INTO graph_conflict (entry, field, current, other, source, found_at)"
                                      " VALUES (?, ?, ?, ?, ?, ?)",
                                      (identifier, field, mine, other, self.source, self.at))

    def relations(self, relations):
        stored = {(row["source_id"], row["type"], row["target_id"]): row
                  for row in self.store.rows("SELECT * FROM graph_relation")}
        for key, new in relations.items():
            row = stored.get(key)
            if row is None:
                self.store.db.execute(
                    "INSERT INTO graph_relation (source_id, type, target_id, origin, confidence, source, loaded_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)", (*key, new["origin"], new["confidence"], self.source, self.at))
                self._record_relation("added", key)
                self.count["added"] += 1
                continue
            changes = [(name, row[name], new[name]) for name in ("origin", "confidence") if row[name] != new[name]]
            if row["source"] != self.source or not changes:
                self.count["unchanged"] += 1
                continue
            self.store.db.execute(
                "UPDATE graph_relation SET origin = ?, confidence = ?, confirmed_by = NULL, confirmed_at = NULL,"
                " loaded_at = ? WHERE source_id = ? AND type = ? AND target_id = ?",
                (new["origin"], new["confidence"], self.at, *key))
            for name, old, value in changes:
                self._record_relation("changed", key, field=name, old=dump(old), new=dump(value))
            self.count["changed"] += 1
        for key, row in stored.items():
            if row["source"] == self.source and key not in relations:
                self.store.db.execute("DELETE FROM graph_relation WHERE source_id = ? AND type = ? AND target_id = ?", key)
                self._record_relation("removed", key)
                self.count["removed"] += 1

    def _record_relation(self, change, key, **values):
        self.store.record(self.at, change, relation_entry(*key), key[0], self.person, about_other=key[2],
                          source=self.source, **values)
