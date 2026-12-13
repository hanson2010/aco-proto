"""Checks events and stores them. What fails a check goes to quarantine with the reason."""
import json
import math
from collections import Counter

from ..pkg import times
from ..pkg.files import is_number, is_text

QUALITIES = {"good": 0, "uncertain": 1, "bad": 2}
COVERS = ("metric", "log", "trace", "change")
LEVELS = ("info", "warning", "error")
SETTING = ("setting", "before", "after")
COUNT = {"kind", "source", "resource", "metric", "at", "value", "unit", "quality"}  # all that a count may contain
FIELD_OF = {"unknown_metric": "metric", "wrong_unit": "unit", "no_time_zone": "at", "clock_ahead": "at",
            "missing_resource": "resource", "unknown_resource": "resource"}


class Unfit(Exception):
    def __init__(self, reason, **values):
        super().__init__(reason)
        self.reason, self.values = reason, values


def require(fits, field):
    if not fits:
        raise Unfit("bad_field", field=field)


class Counts:
    """Recognises counts of people. They may contain nothing about a person."""

    def __init__(self, resources, known, counters):
        self.places = counters | {resources[counter]["location"] for counter in counters}
        self.counters, self.metrics = counters, {name for counter in counters for name in known[counter]}

    def has(self, event):
        """Also when it names the area instead of the counter, or no resource at all."""
        def one_of(name, names):
            return isinstance(event.get(name), str) and event[name] in names
        return isinstance(event, dict) and event.get("kind") != "source" and (
            one_of("resource", self.places) or one_of("metric", self.metrics))

    @staticmethod
    def check(event):
        """Refuses the whole record. The reason never repeats what it contains."""
        more = sorted(set(event) - COUNT)
        if more:
            raise Unfit("more_than_count", fields=", ".join(more))
        require(event.get("kind") == "metric", "kind")


class Intake:
    def __init__(self, store, metrics, resources, counts):
        self.counts = counts
        self.store, self.metrics, self.resources = store, metrics, resources
        self.points = {(row["resource"], row["metric"]): row["number"]
                       for row in store.rows("SELECT * FROM signals_point")}

    def take(self, run, events, now):
        """Stores the events that arrived now. Returns how many were accepted, repeated and quarantined."""
        count = Counter(accepted=0, repeated=0, quarantined=0)
        with self.store.change():
            for event in events:
                counted = self.counts.has(event)
                try:
                    if counted:
                        self.counts.check(event)
                    count["accepted" if self._store(run, event, now) else "repeated"] += 1
                except Unfit as unfit:
                    if counted and unfit.reason in FIELD_OF:
                        unfit = Unfit("bad_field", field=FIELD_OF[unfit.reason])
                    self._quarantine(run, {"source": event.get("source")} if counted else event, now, unfit, not counted)
                    count["quarantined"] += 1
        return dict(count)

    def _store(self, run, event, now):
        if not isinstance(event, dict):
            raise Unfit("bad_field", field="kind")
        kind = event.get("kind")
        if kind not in ("metric", "log", "trace", "change", "alert", "source"):
            raise Unfit("bad_field", field="kind")
        require(is_text(event.get("source")) and isinstance(event["source"], str), "source")
        at = self._time(event, now)
        if kind == "source":
            return self._source(run, event, at, now)
        resource = event.get("resource")
        if resource is None or resource == "":
            raise Unfit("missing_resource")
        if not isinstance(resource, str) or resource not in self.resources:
            raise Unfit("unknown_resource", resource=str(resource))
        if kind == "metric":
            return self._reading(run, event, at, now)
        require(isinstance(event.get("id"), str) and event["id"], "id")
        return self.store.db.execute(
            "INSERT OR IGNORE INTO signals_event (run, kind, source, id, resource, at, arrived, content)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (run, kind, event["source"], event["id"], resource, at, now,
             json.dumps(getattr(self, f"_{kind}")(event), ensure_ascii=False))).rowcount

    def _time(self, event, now):
        at = times.parse(event.get("at"))
        if at is None:
            raise Unfit("bad_field", field="at")
        if at.tzinfo is None:
            raise Unfit("no_time_zone", at=event["at"])
        at = math.floor(at.timestamp())
        if at - now > self.metrics.settings["clock_ahead_s"]:
            raise Unfit("clock_ahead", source=event["source"], seconds=at - now)
        return at

    def _reading(self, run, event, at, now):
        resource, name = event["resource"], event.get("metric")
        metric = self.resources[resource].get(name) if isinstance(name, str) else None
        if metric is None or metric.calculated:
            raise Unfit("unknown_metric", resource=resource, metric=str(name))
        if event.get("unit") != metric.unit:
            raise Unfit("wrong_unit", metric=name, unit=str(event.get("unit")), expected=metric.unit)
        quality = QUALITIES.get(event.get("quality")) if isinstance(event.get("quality"), str) else None
        require(quality is not None, "quality")
        require(is_number(event.get("value")) and math.isfinite(event["value"]), "value")
        return self.store.db.execute("INSERT OR IGNORE INTO signals_reading VALUES (?, ?, ?, ?, ?, ?)",
                                     (run, self.point(resource, name), at, now, event["value"], quality)).rowcount

    def add_calculated(self, run, readings, now):
        """readings: (resource, metric, time, value)."""
        with self.store.change():
            self.store.db.executemany("INSERT OR IGNORE INTO signals_reading VALUES (?, ?, ?, ?, ?, 0)", [
                (run, self.point(resource, metric), at, now, value) for resource, metric, at, value in readings])

    def point(self, resource, metric):
        key = resource, metric
        if key not in self.points:
            self.points[key] = self.store.db.execute(
                "INSERT INTO signals_point (resource, metric) VALUES (?, ?)", key).lastrowid
        return self.points[key]

    @staticmethod
    def _log(event):
        require(event.get("level") in LEVELS, "level")
        require(is_text(event.get("text")), "text")
        return {"level": event["level"], "text": event["text"]}

    @staticmethod
    def _trace(event):
        require(isinstance(event.get("trace"), str), "trace")
        require(event.get("parent") is None or isinstance(event["parent"], str), "parent")
        require(is_number(event.get("duration_ms")) and event["duration_ms"] >= 0, "duration_ms")
        return {"trace": event["trace"], "parent": event.get("parent"), "duration_ms": event["duration_ms"]}

    @staticmethod
    def _change(event):
        """A change of a setting can also name it, with its value before and after."""
        require(is_text(event.get("text")), "text")
        given = [name for name in SETTING if event.get(name) is not None]
        for name in SETTING if given else ():
            require(is_text(event.get(name)), name)
        return {"text": event["text"], **{name: event[name] for name in given}}

    @staticmethod
    def _alert(event):
        require(is_text(event.get("text")), "text")
        return {"text": event["text"]}

    def _source(self, run, event, at, now):
        """A source says what it covers, whether it can be read, and through which resource its data arrives."""
        covers, resources, point = event.get("covers"), event.get("resources"), event.get("point")
        require(isinstance(covers, list) and covers and all(item in COVERS for item in covers), "covers")
        require(resources is None or isinstance(resources, list), "resources")
        require(event.get("state") in ("readable", "unreadable"), "state")
        for resource in (*(resources or ()), *([] if point is None else [point])):
            if resource not in self.resources:
                raise Unfit("unknown_resource", resource=str(resource))
        self.store.db.execute("INSERT OR REPLACE INTO signals_source VALUES (?, ?, ?, ?, ?)",
                              (run, event["source"], json.dumps(covers),
                               None if resources is None else json.dumps(resources), point))
        if event["state"] == "readable":
            self.store.db.execute("UPDATE signals_outage SET until = ? WHERE run = ? AND source = ? AND until IS NULL",
                                  (at, run, event["source"]))
        elif not self.store.rows("SELECT 1 FROM signals_outage WHERE run = ? AND source = ? AND until IS NULL",
                                 run, event["source"]):
            self.store.db.execute("INSERT OR IGNORE INTO signals_outage VALUES (?, ?, ?, NULL, ?)",
                                  (run, event["source"], at, now))
        return 1

    def _quarantine(self, run, event, now, unfit, content=True):
        source = event.get("source") if isinstance(event, dict) else None
        self.store.db.execute(
            "INSERT INTO signals_quarantine (run, arrived, source, reason, reason_values, content)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (run, now, source if isinstance(source, str) else None, unfit.reason,
             json.dumps(unfit.values, ensure_ascii=False), json.dumps(event if content else None, ensure_ascii=False)))
