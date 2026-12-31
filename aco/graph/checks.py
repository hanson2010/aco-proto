"""Checks of catalogue entries. Every problem is collected, not only the first."""
import json
import re

from ..pkg.errors import problem
from ..pkg.files import is_number, is_text
from .store import dump, relation_entry
from .types import DOMAINS, field_fits

IDENTIFIER = re.compile(r"(it|mec|apt):([a-z][a-z0-9-]*):([a-z0-9][a-z0-9.-]*)")
CRITICALITIES = ("P0", "P1", "P2", "P3")
STATUSES = ("planned", "in_service", "standby", "maintenance", "retired")
ORIGINS = ("import", "manual", "discovery")
COMMON = ("name", "criticality", "safety_critical", "location", "team", "system", "status", "tags")
ALLOWED = {"id", "fields", "origin", "confidence", *COMMON}


def read_resource(item, types, problems):
    """The checked resource, or None when it cannot be identified."""
    identifier = item.get("id") if isinstance(item, dict) else item
    parts = IDENTIFIER.fullmatch(identifier) if isinstance(identifier, str) else None
    if not parts or not isinstance(item, dict):
        problems.append(problem("refused.bad_id", id=dump(identifier)))
        return None
    domain, kind = DOMAINS[parts[1]], parts[2]
    definition = types.resources.get(kind)
    if not definition:
        problems.append(problem("refused.unknown_type", id=identifier, type=kind))
        return None
    if definition["domain"] != domain:
        problems.append(problem("refused.wrong_domain", id=identifier, type=kind, domain=definition["domain"]))
        return None
    for field in sorted(set(item) - ALLOWED):
        problems.append(problem("refused.unknown_field", id=identifier, field=field))

    content = {name: item.get(name) for name in COMMON}
    if content["safety_critical"] is None:
        content["safety_critical"] = definition.get("always_safety_critical", False)
    if content["tags"] is None:
        content["tags"] = []
    content["fields"] = item.get("fields", {})
    check_content(identifier, kind, types, content, problems)
    return {"id": identifier, "type": kind, "domain": domain, "content": content,
            **read_trust(item, identifier, problems)}


def read_relation(item, types, problems):
    ends = [item.get(name) for name in ("source", "type", "target")] if isinstance(item, dict) else []
    if len(ends) != 3 or not all(isinstance(end, str) and end for end in ends):
        problems.append(problem("refused.bad_relation", entry=dump(item)))
        return None
    entry = relation_entry(*ends)
    for field in sorted(set(item) - {"source", "type", "target", "origin", "confidence"}):
        problems.append(problem("refused.unknown_field", id=entry, field=field))
    if ends[1] not in types.relations:
        problems.append(problem("refused.unknown_relation_type", entry=entry, type=ends[1]))
    return {"key": tuple(ends), **read_trust(item, entry, problems)}


def read_trust(item, name, problems):
    """Origin and confidence. Discovery has to state its confidence; people and imports may."""
    origin = item.get("origin", "import")
    confidence = item.get("confidence", None if origin == "discovery" else 1.0)
    if origin not in ORIGINS:
        problems.append(problem("refused.bad_value", id=name, field="origin"))
    if confidence is None:
        problems.append(problem("refused.missing_field", id=name, field="confidence"))
    elif not is_number(confidence) or not 0 <= confidence <= 1:
        problems.append(problem("refused.bad_value", id=name, field="confidence"))
    return {"origin": origin, "confidence": confidence}


def check_content(identifier, kind, types, content, problems):
    definition = types.resources[kind]
    fits = {
        "name": is_text,
        "criticality": lambda value: value in CRITICALITIES,
        "location": lambda value: isinstance(value, str),
        "team": is_text,
        "status": lambda value: value in STATUSES,
        "safety_critical": lambda value: isinstance(value, bool),
        "tags": lambda value: isinstance(value, list) and all(isinstance(tag, str) for tag in value),
    }
    # Airport services and locations need no owner, place or status.
    optional = ("location", "team", "status") if definition["domain"] == "APT" else ()
    for field, fit in fits.items():
        if content[field] is None:
            if field not in optional:
                problems.append(problem("refused.missing_field", id=identifier, field=field))
        elif not fit(content[field]):
            problems.append(problem("refused.bad_value", id=identifier, field=field))
    system = content.get("system")  # not in entries of earlier versions
    if system is not None and definition["domain"] == "APT":
        problems.append(problem("refused.unknown_field", id=identifier, field="system"))
    elif system is not None and (not isinstance(system, str) or system not in types.systems):
        problems.append(problem("refused.unknown_owner", id=identifier, system=system if isinstance(system, str) else dump(system)))
    if definition.get("always_safety_critical") and content["safety_critical"] is False:
        problems.append(problem("refused.must_be_critical", id=identifier, type=kind))

    values = content["fields"]
    if not isinstance(values, dict):
        problems.append(problem("refused.bad_value", id=identifier, field="fields"))
        return
    for name, field in definition["fields"].items():
        if values.get(name) is None:
            if field.get("required"):
                problems.append(problem("refused.missing_field", id=identifier, field=name))
        elif not field_fits(values[name], field):
            problems.append(problem("refused.bad_value", id=identifier, field=name))
    for low, high in definition.get("ranges", ()):
        if is_number(values.get(low)) and is_number(values.get(high)) and values[low] >= values[high]:
            problems.append(problem("refused.bad_value", id=identifier, field=high))
    for name in sorted(set(values) - set(definition["fields"])):
        problems.append(problem("refused.unknown_field", id=identifier, field=name))


def check_together(store, types, resources, relations, source, problems):
    """Checks the catalogue as it would be after the source's entries have been written."""
    stored = {row["id"]: row for row in store.rows("SELECT * FROM graph_resource")}
    removed = {identifier for identifier, row in stored.items()
               if row["source"] == source and identifier not in resources}
    present = (set(stored) - removed) | set(resources)

    for identifier, record in resources.items():
        check_location(identifier, record["content"]["location"], present, types, problems)
    for key in relations:
        for end in (key[0], key[2]):
            if end not in present:
                problems.append(problem("refused.unknown_end", entry=relation_entry(*key), id=end))

    # Entries of other sources stay, so they must still fit the types and find what they refer to.
    for identifier, row in stored.items():
        if row["source"] == source:
            continue
        if row["location"] in removed:
            problems.append(problem("refused.still_needed", id=row["location"], entry=identifier,
                                    source=row["source"]))
        definition = types.resources.get(row["type"])
        if not definition or definition["domain"] != row["domain"]:
            problems.append(problem("refused.unknown_type", id=identifier, type=row["type"]))
        else:
            check_content(identifier, row["type"], types, json.loads(row["content"]), problems)
    for row in store.rows("SELECT * FROM graph_relation WHERE source <> ?", source):
        entry = relation_entry(row["source_id"], row["type"], row["target_id"])
        for end in (row["source_id"], row["target_id"]):
            if end in removed:
                problems.append(problem("refused.still_needed", id=end, entry=entry, source=row["source"]))
        if row["type"] not in types.relations:
            problems.append(problem("refused.unknown_relation_type", entry=entry, type=row["type"]))


def check_location(identifier, location, present, types, problems):
    if not isinstance(location, str):
        return
    kind = location.split(":")[1] if location in present else None
    if location == identifier or not types.resources.get(kind, {}).get("location", False):
        problems.append(problem("refused.unknown_location", id=identifier, location=location))
