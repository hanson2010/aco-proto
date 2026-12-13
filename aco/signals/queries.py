"""Reading stored data. Every answer says whether its sources could be read."""
import json
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Reading:
    resource: str
    metric: str
    at: int
    value: float
    quality: int  # 0 good, 1 uncertain, 2 bad
    arrived: int = 0


@dataclass
class Event:
    number: int
    kind: str
    source: str
    id: str
    resource: str
    at: int
    content: dict


@dataclass
class Answer:
    """failed: not everything could be read; empty: all was read and nothing found; found."""
    items: list
    readable: bool
    sources: list = field(default_factory=list)
    since: int = 0
    until: int = 0

    @property
    def state(self):
        return "found" if self.items else "empty" if self.readable else "failed"

    def only(self, fits):
        return replace(self, items=[item for item in self.items if fits(item)])


def covering(store, run, kind, resource):
    """Sources that cover a kind of data for a resource, or for any resource when it is None."""
    found = []
    for row in store.rows("SELECT * FROM signals_source WHERE run = ? ORDER BY source", run):
        resources = row["resources"] and json.loads(row["resources"])
        if kind in json.loads(row["covers"]) and (resource is None or resources is None or resource in resources):
            found.append(row["source"])
    return found


def events(store, run, kind, resource, since, until, arrived=None):
    arrived = until if arrived is None else arrived
    sources = covering(store, run, kind, resource)
    unreadable = {row["source"] for row in store.rows(
        "SELECT source FROM signals_outage WHERE run = ? AND since <= ? AND (until IS NULL OR until >= ?)"
        " AND arrived <= ?", run, until, since, arrived)}
    rows = store.rows(
        "SELECT * FROM signals_event WHERE run = ?1 AND kind = ?2 AND (?3 IS NULL OR resource = ?3)"
        " AND at BETWEEN ?4 AND ?5 AND arrived <= ?6 ORDER BY at, number", run, kind, resource, since, until, arrived)
    items = [Event(row["number"], row["kind"], row["source"], row["id"], row["resource"], row["at"],
                   json.loads(row["content"])) for row in rows]
    return Answer(items, bool(sources) and not unreadable & set(sources), sources, since, until)


def readings(store, run, point, resource, metric, since, until, arrived=None):
    """Plain list, because a reading that did not come is a finding of its own."""
    return [Reading(resource, metric, row["at"], row["value"], row["quality"], row["arrived"]) for row in store.rows(
        "SELECT at, value, quality, arrived FROM signals_reading WHERE run = ? AND point = ? AND at BETWEEN ? AND ?"
        " AND arrived <= ? ORDER BY at", run, point, since, until, until if arrived is None else arrived)]


def quarantine(store, run):
    return store.rows("SELECT * FROM signals_quarantine WHERE run = ? ORDER BY number", run)


def expire(store, run, now, days):
    """Removes what is older than its period and not kept as evidence. Returns the number of removed records."""
    limit = {kind: now - round(days[kind] * 86400) for kind in days}
    with store.change():
        removed = {"metric": store.db.execute(
            "DELETE FROM signals_reading WHERE run = ? AND at < ? AND NOT EXISTS (SELECT 1 FROM signals_kept AS kept"
            " WHERE kept.run = signals_reading.run AND kept.point = signals_reading.point"
            " AND signals_reading.at BETWEEN kept.since AND kept.until)", (run, limit["metric"])).rowcount}
        for name, kinds in (("log", ("log", "log")), ("trace", ("trace", "trace")), ("event", ("change", "alert"))):
            removed[name] = store.db.execute(
                "DELETE FROM signals_event WHERE run = ? AND at < ? AND kind IN (?, ?) AND number NOT IN"
                " (SELECT event FROM signals_kept WHERE event IS NOT NULL)", (run, limit[name], *kinds)).rowcount
        removed["event"] += store.db.execute("DELETE FROM signals_quarantine WHERE run = ? AND arrived < ?",
                                             (run, limit["event"])).rowcount
        removed["forecast"] = store.db.execute("DELETE FROM signals_forecast WHERE run = ? AND at < ?",
                                               (run, limit["forecast"])).rowcount
    return removed
