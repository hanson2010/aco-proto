"""Resource types, relation types and graph settings, read from files on each start."""
import re
from pathlib import Path

from ..pkg import times
from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, is_text, read_json

DOMAINS = {"it": "IT", "mec": "MEC", "apt": "APT"}
KINDS = ("text", "number", "boolean", "choice")
AFFECTED = ("source", "target", "none")
LOCATED_IN = "LOCATED_IN"
SYSTEM = re.compile(r"[a-z][a-z0-9-]*")


def field_fits(value, field):
    if field["kind"] == "text":
        return is_text(value)
    if field["kind"] == "number":
        return is_number(value)
    if field["kind"] == "boolean":
        return isinstance(value, bool)
    return value in field["choices"]


class Types:
    """resources: type name -> definition; relations: relation type -> definition; systems: key -> name, in the order of the pages."""

    def side(self, kind, source):
        """What a relation is called from one of its resources: its name from the source, its reverse from the target."""
        return self.relations[kind]["name" if source else "reverse"]

    def __init__(self, folder):
        folder = Path(folder)
        problems = []
        self.resources = {}
        for path in sorted((folder / "types").glob("*.json")):
            definition = read_json(path, problems)
            if definition is not None and self._check_type(path, definition, problems):
                self.resources[path.stem] = {"fields": {}, **definition}
        self.relations = self._read_relations(folder / "relations.json", problems)
        self.systems = self._read_systems(folder / "systems.json", problems)
        self.settings = self._read_settings(folder / "settings.json", problems)
        if problems:
            raise Refused(*problems)

    @staticmethod
    def _check_type(path, definition, problems):
        def bad(item):
            problems.append(problem("refused.bad_type_file", file=path.name, item=item))
            return False

        if not isinstance(definition, dict):
            return bad("type")
        if definition.get("domain") not in DOMAINS.values():
            return bad("domain")
        if not is_text(definition.get("name")):
            return bad("name")
        for flag in ("always_safety_critical", "airport_service", "location"):
            if not isinstance(definition.get(flag, False), bool):
                return bad(flag)
        reserve = definition.get("reserve", {"active": "", "left": ""})  # two metrics
        if not isinstance(reserve, dict) or set(reserve) != {"active", "left"} \
                or not all(isinstance(name, str) for name in reserve.values()):
            return bad("reserve")
        fields = definition.get("fields", {})
        if not isinstance(fields, dict):
            return bad("fields")
        ranges = definition.get("ranges", [])  # pairs of fields, the lower one first
        if not isinstance(ranges, list) or not all(isinstance(pair, list) and len(pair) == 2 and all(
                isinstance(fields.get(name), dict) and fields[name].get("kind") == "number" for name in pair) for pair in ranges):
            return bad("ranges")
        for name, field in fields.items():
            if not isinstance(field, dict) or field.get("kind") not in KINDS or not is_text(field.get("name")):
                return bad(name)
            if field["kind"] == "choice" and not (isinstance(field.get("choices"), list) and field["choices"]):
                return bad(name)
        return True

    @staticmethod
    def _read_relations(path, problems):
        content = read_json(path, problems)
        if content is None:
            return {}
        if not isinstance(content, dict):
            problems.append(problem("refused.bad_type_file", file=path.name, item="relations"))
            return {}
        if LOCATED_IN not in content:  # every location uses it
            problems.append(problem("refused.bad_type_file", file=path.name, item=LOCATED_IN))
        for name, definition in content.items():
            if (not isinstance(definition, dict) or definition.get("affected") not in AFFECTED
                    or not is_text(definition.get("name")) or not is_text(definition.get("reverse"))):
                problems.append(problem("refused.bad_type_file", file=path.name, item=name))
        return content

    @staticmethod
    def _read_systems(path, problems):
        """The owning systems. An airport without the file has none."""
        content = read_json(path, problems) if path.exists() else {}
        if content is not None and not isinstance(content, dict):
            problems.append(problem("refused.bad_type_file", file=path.name, item="systems"))
        if not isinstance(content, dict):
            return {}
        for key, name in content.items():
            if not SYSTEM.fullmatch(key) or not is_text(name):
                problems.append(problem("refused.bad_type_file", file=path.name, item=key))
        return content

    @staticmethod
    def _read_settings(path, problems):
        content = read_json(path, problems)
        if content is None:
            return {}
        limit, days = ((content.get("confidence_limit"), content.get("recheck_days"))
                       if isinstance(content, dict) else (None, None))
        if not is_number(limit) or not 0 <= limit <= 1:
            problems.append(problem("refused.bad_type_file", file=path.name, item="confidence_limit"))
        if not is_number(days) or days <= 0:
            problems.append(problem("refused.bad_type_file", file=path.name, item="recheck_days"))
        if not isinstance(content, dict) or times.zone(content.get("utc_offset")) is None:
            problems.append(problem("refused.bad_type_file", file=path.name, item="utc_offset"))
        return content
