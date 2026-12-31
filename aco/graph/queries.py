"""Lookups, and the search for what a failure affects and what can cause it."""
import datetime
import json
from collections import deque
from dataclasses import dataclass

from ..pkg.errors import Refused, problem
from ..pkg.times import stamp, utc_now
from .store import IN_USE, relation_entry
from .types import LOCATED_IN


@dataclass
class Hit:
    id: str
    path: list  # of (relation type, identifier), from the given resource to this one
    criticality: str


@dataclass
class Result:
    start: str
    services: list
    resources: list
    left_out: list  # uncertain entries that the search met and did not use


def failure_steps(store, types):
    """Every relation as (resource that fails, resource affected by this, relation type, entry)."""
    rows = [(row["source_id"], row["type"], row["target_id"]) for row in store.rows("SELECT * FROM graph_relation")]
    rows += [(row["id"], LOCATED_IN, row["location"])
             for row in store.rows("SELECT id, location FROM graph_resource WHERE location IS NOT NULL")]
    for source, kind, target in rows:
        affected = types.relations[kind]["affected"]
        entry = relation_entry(source, kind, target)
        if affected == "source":
            yield target, source, kind, entry
        elif affected == "target":
            yield source, target, kind, entry


class Paths:
    """Failure paths between all resources, as they were when this object was made."""

    def __init__(self, store, types):
        self.waiting = {entry for entry, _ in pending(store, types)}
        self.affected_side = {kind: item["affected"] for kind, item in types.relations.items()}
        self.steps = {True: {}, False: {}}
        self.found = {}
        for cause, affected, kind, entry in failure_steps(store, types):
            self.steps[True].setdefault(cause, []).append((affected, kind, entry))
            self.steps[False].setdefault(affected, []).append((cause, kind, entry))

    def affected(self, identifier):
        """Every resource that this one can affect, with its path."""
        return self.search(identifier, True)[0]

    def causes(self, identifier):
        return self.search(identifier, False)[0]

    def direct(self, identifier):
        """Everything that this one affects one step away."""
        return {there for there, _, entry in self.steps[True].get(identifier, []) if not {there, entry} & self.waiting}

    def direct_named(self, identifier, forward):
        """What this one affects (forward) or what affects it, one step away -> (relation type, whether this one is
        the source of the relation). Locations count only forward, as in direct and direct_causes."""
        found = {}
        for there, kind, entry in self.steps[forward].get(identifier, []):
            if not {there, entry} & self.waiting and (forward or kind != LOCATED_IN):
                found.setdefault(there, (kind, (self.affected_side[kind] == "target") == forward))
        return found

    def direct_causes(self, identifier):
        """Causes one step away, without locations."""
        return {there for there, kind, entry in self.steps[False].get(identifier, [])
                if kind != LOCATED_IN and not {there, entry} & self.waiting}

    def search(self, start, forward):
        if (start, forward) in self.found:
            return self.found[start, forward]
        # Breadth first: each resource is visited once, by its shortest path, so circles end.
        paths, left_out, queue = {start: []}, set(), deque([start])
        while queue:
            here = queue.popleft()
            for there, kind, entry in sorted(self.steps[forward].get(here, [])):
                if there in paths:
                    continue
                uncertain = {entry, there} & self.waiting
                if uncertain:
                    left_out |= uncertain
                    continue
                paths[there] = paths[here] + [(kind, there)]
                queue.append(there)
        del paths[start]
        self.found[start, forward] = paths, left_out
        return paths, left_out


def sources(store, types, kind, target):
    """Every resource with a relation of this type to the target, with its status. Uncertain relations do not count."""
    return {row["id"]: row["status"] for row in store.rows(
        "SELECT id, json_extract(content, '$.status') AS status FROM graph_relation AS link JOIN graph_resource ON id = link.source_id"
        " WHERE link.type = ? AND link.target_id = ? AND (link.confidence >= ?"
        " OR link.confirmed_at IS NOT NULL) ORDER BY id",
        kind, target, types.settings["confidence_limit"])}


def targets(store, types, kind, source):
    """The other direction: every resource to which this one has a relation of this type."""
    return [row["target_id"] for row in store.rows(
        "SELECT target_id FROM graph_relation WHERE type = ? AND source_id = ? AND (confidence >= ?"
        " OR confirmed_at IS NOT NULL) ORDER BY target_id", kind, source, types.settings["confidence_limit"])]


def links(store, types):
    """Every relation in use as (source, relation type, target), the locations included."""
    limit = types.settings["confidence_limit"]
    found = [tuple(row) for row in store.rows(f"SELECT source_id, type, target_id FROM graph_relation WHERE {IN_USE}", limit)]
    return sorted(found + [(row["id"], LOCATED_IN, row["location"])
                           for row in store.rows(f"SELECT id, location FROM graph_resource WHERE location IS NOT NULL AND {IN_USE}", limit)])


def around(store, types, identifier):
    """Every relation of this resource, its location included -> (other resource, relation type, whether this one is
    the source, whether the relation is in use)."""
    store.resource(identifier)
    limit = types.settings["confidence_limit"]
    found = [(row["other"], row["type"], bool(row["out"]), bool(row["used"])) for row in store.rows(
        f"SELECT target_id AS other, type, 1 AS out, {IN_USE} AS used FROM graph_relation WHERE source_id = ?"
        f" UNION ALL SELECT source_id, type, 0, {IN_USE} FROM graph_relation WHERE target_id = ?", limit, identifier, limit, identifier)]
    found += [(row["location"], LOCATED_IN, True, True) for row in store.rows(
        "SELECT location FROM graph_resource WHERE id = ? AND location IS NOT NULL", identifier)]
    found += [(row["id"], LOCATED_IN, False, True) for row in store.rows("SELECT id FROM graph_resource WHERE location = ?", identifier)]
    return sorted(found, key=lambda item: (item[1], not item[2], item[0]))


def impact(store, types, identifier):
    return _search(store, types, identifier, forward=True)


def causes(store, types, identifier):
    return _search(store, types, identifier, forward=False)


def _search(store, types, start, forward):
    store.resource(start)
    resources = {row["id"]: row for row in store.rows("SELECT * FROM graph_resource")}
    paths, left_out = Paths(store, types).search(start, forward)
    hits = sorted((Hit(there, path, resources[there]["criticality"]) for there, path in paths.items()),
                  key=lambda hit: (len(hit.path), hit.criticality, hit.id))

    def is_service(hit):
        return types.resources[resources[hit.id]["type"]].get("airport_service", False)

    return Result(start, [hit for hit in hits if is_service(hit)], [hit for hit in hits if not is_service(hit)],
                  sorted(left_out))


def find(store, kind=None, domain=None, location=None, criticality=None, tag=None, system=None):
    inside = None
    if location:
        store.resource(location)
        inside = {row[0] for row in store.rows(
            "WITH RECURSIVE inside (id) AS (VALUES (?) UNION SELECT graph_resource.id FROM graph_resource"
            " JOIN inside ON graph_resource.location = inside.id) SELECT id FROM inside", location)} - {location}
    found = store.rows(
        "SELECT * FROM graph_resource WHERE (?1 IS NULL OR type = ?1) AND (?2 IS NULL OR domain = ?2)"
        " AND (?3 IS NULL OR criticality = ?3) ORDER BY id", kind, domain, criticality)
    contents = {row["id"]: json.loads(row["content"]) for row in found} if tag or system else {}
    return [row for row in found
            if (inside is None or row["id"] in inside) and (not tag or tag in contents[row["id"]]["tags"])
            and (not system or contents[row["id"]].get("system") == system)]


def entries(store, condition="1", *values):
    """Resources and relations in one form, for lists that treat them alike."""
    for row in store.rows(f"SELECT * FROM graph_resource WHERE {condition} ORDER BY id", *values):
        yield row["id"], row
    for row in store.rows(f"SELECT * FROM graph_relation WHERE {condition} ORDER BY source_id, type, target_id", *values):
        yield relation_entry(row["source_id"], row["type"], row["target_id"]), row


def pending(store, types):
    return list(entries(store, f"NOT {IN_USE}", types.settings["confidence_limit"]))


def stale(store, types, now=None):
    oldest = stamp((now or utc_now()) - datetime.timedelta(days=types.settings["recheck_days"]))
    listed = [(entry, row["confirmed_at"] or row["loaded_at"]) for entry, row in entries(store)]
    return sorted(((entry, at) for entry, at in listed if at < oldest), key=lambda item: (item[1], item[0]))


def history(store, identifier):
    found = store.rows("SELECT * FROM graph_history WHERE about = ?1 OR about_other = ?1 ORDER BY number", identifier)
    if not found:
        raise Refused(problem("refused.unknown_resource", id=identifier))
    return found


def open_conflicts(store):
    return store.rows("SELECT graph_conflict.*, graph_resource.source AS owner FROM graph_conflict JOIN graph_resource"
                      " ON graph_resource.id = graph_conflict.entry WHERE decision IS NULL ORDER BY number")
