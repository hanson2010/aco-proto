"""What other areas and the command line may use of the resource graph."""
import json

from ..people.service import People
from ..pkg import times
from ..pkg.errors import Refused, problem
from . import decisions, loading, queries
from .store import Store
from .types import Types


class Graph:
    def __init__(self, database, catalogue, create=False):
        self.types = Types(catalogue)
        self.store = Store(database, create=create)
        try:
            self.people = People(database, create=create)
        except Refused:
            self.store.close()
            raise

    @property
    def zone(self):
        return times.zone(self.types.settings["utc_offset"])

    def paths(self):
        """Failure paths for an area that asks for many of them."""
        return queries.Paths(self.store, self.types)

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.close()

    def close(self):
        self.store.close()
        self.people.close()

    def load(self, folder, source, person, now=None, check=False):
        person = self.people.need(person, "data", "load", source)
        return loading.load(self.store, self.types, folder, source, person, now, check)

    def show(self, identifier):
        return self._resource(self.store.resource(identifier))

    def find(self, **filters):
        system = filters.get("system")
        if system and system not in self.types.systems:
            raise Refused(problem("refused.no_such_system", system=system, systems=", ".join(self.types.systems) or "–"))
        return [self._resource(row) for row in queries.find(self.store, **filters)]

    def around(self, identifier):
        """Every relation of this resource: [(other resource, relation type, whether this one is its source, in use)]."""
        return queries.around(self.store, self.types, identifier)

    def links(self):
        """Every relation in use: [(source, relation type, target)], sorted."""
        return queries.links(self.store, self.types)

    def standbys(self, identifier):
        """The resources that can replace this one -> their status."""
        return queries.sources(self.store, self.types, "STANDBY_FOR", identifier)

    def replaces(self, identifier):
        """The resources that this one can replace."""
        return queries.targets(self.store, self.types, "STANDBY_FOR", identifier)

    def serving(self, identifier):
        """The resources that serve an airport service directly."""
        return list(queries.sources(self.store, self.types, "SERVES", identifier))

    def parts(self, identifier):
        """The resources that this one consists of, for example the conveyors of a line."""
        return list(queries.sources(self.store, self.types, "PART_OF", identifier))

    def whole(self, identifier):
        """The resource that this one is part of, or None."""
        return next(iter(queries.targets(self.store, self.types, "PART_OF", identifier)), None)

    def fed(self, identifiers):
        """Every resource that receives something from one of these, directly or through others."""
        found, waiting = set(), list(identifiers)
        while waiting:
            for target in queries.targets(self.store, self.types, "FEEDS", waiting.pop()):
                if target not in found:
                    found.add(target)
                    waiting.append(target)
        return sorted(found - set(identifiers))

    def impact(self, identifier):
        return self._result(queries.impact(self.store, self.types, identifier))

    def causes(self, identifier):
        return self._result(queries.causes(self.store, self.types, identifier))

    def pending(self):
        return [self._entry(entry, row) for entry, row in queries.pending(self.store, self.types)]

    def confirm(self, entry, person, now=None):
        person = self.people.need(person, "data", "confirm", entry)
        decisions.confirm(self.store, entry, person, now)

    def conflicts(self):
        return [{**{name: row[name] for name in ("number", "entry", "field", "owner", "source", "found_at")},
                 "current": json.loads(row["current"]), "other": json.loads(row["other"])}
                for row in queries.open_conflicts(self.store)]

    def decide(self, number, use_other, person, now=None):
        person = self.people.need(person, "data", "decide", number)
        decisions.decide(self.store, self.types, number, use_other, person, now)

    def history(self, identifier):
        return [{**{name: row[name] for name in ("at", "change", "entry", "field", "source", "person")},
                 "old": json.loads(row["old"] or "null"), "new": json.loads(row["new"] or "null")}
                for row in queries.history(self.store, identifier)]

    def stale(self, now=None):
        return [{"entry": entry, "checked_at": at} for entry, at in queries.stale(self.store, self.types, now)]

    @staticmethod
    def _entry(entry, row):
        return {"entry": entry,
                **{name: row[name] for name in ("origin", "confidence", "source", "confirmed_by", "confirmed_at")}}

    def _resource(self, row):
        in_use = row["confidence"] >= self.types.settings["confidence_limit"] or row["confirmed_at"] is not None
        trust = self._entry(row["id"], row)
        del trust["entry"]
        return {"id": row["id"], "type": row["type"], "domain": row["domain"], "system": None, **json.loads(row["content"]),
                **trust, "in_use": in_use}

    def _result(self, result):
        def hits(found):
            return [{"id": hit.id, "name": self.show(hit.id)["name"], "criticality": hit.criticality,
                     "path": [{"relation": kind, "id": there} for kind, there in hit.path]} for hit in found]

        return {"start": result.start, "services": hits(result.services), "resources": hits(result.resources),
                "left_out": result.left_out}
