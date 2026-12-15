"""Watches the readings of one run and starts and ends alerts."""
import json
from dataclasses import astuple, dataclass, field

from .ranges import BAD, normal_range, slot
from .wear import HOUR


@dataclass
class Watched:
    """What is known about one metric of one resource."""
    read: int  # time of the newest reading that was looked at
    good: int  # time of the newest usable reading
    outside_since: int | None = None
    outside_count: int = 0
    inside_since: int | None = None
    outside: bool = False  # the newest usable reading
    crossings: list = field(default_factory=list)  # times at which it left or entered its range
    unstable: bool = False


def alone(detail):
    """Whether only the learned method warns. Alerts of older versions name no rule."""
    return bool(detail.get("learned")) and not detail.get("rule")


class Watcher:
    def __init__(self, store, signals, settings, run, paths, normals, learned):
        self.store, self.signals, self.settings, self.run, self.paths = store, signals, settings, run, paths
        self.normals, self.learned, self.hour = normals, learned, None
        self.out = set()  # resources that were taken out of use
        self.planned = {}  # resource -> number of the announced maintenance, in the present step
        self.again = []  # closed incidents that were opened again in the present step
        self.watched, self.ranges, self.active, self.received = {}, {}, {}, set()

    def saved(self):
        """Everything that is not stored elsewhere, so that a run can go on in another start of the program."""
        return {"watched": [[*key, *astuple(state)] for key, state in self.watched.items()],
                "active": [[*key, number] for key, number in self.active.items()], "received": sorted(self.received),
                "hour": self.hour}

    def restore(self, saved):
        self.watched = {(resource, name): Watched(*state) for resource, name, *state in saved["watched"]}
        self.active = {tuple(key): number for *key, number in saved["active"]}
        self.received, self.hour = set(saved["received"]), saved.get("hour")

    def step(self, now):
        """Returns the numbers of the new alerts that belong to an incident."""
        self.out = self.store.in_use(self.run, "out")
        self.again, new, silent = [], self._maintenance(now), {}
        full_hour, self.hour = now // HOUR != self.hour, now // HOUR
        for resource, metrics in self.signals.expected(self.run).items():
            for name, metric in metrics.items():
                # The first look only accepts readings from now on; everything before is history.
                state = self.watched.setdefault((resource, name), Watched(now - 1, now))
                if now - state.read >= metric.interval:
                    new += self._read(resource, name, metric, state, now)
            if full_hour and self.normals.wearing(metrics):
                new += self._decline(resource, metrics, now)
            new += self._silence(resource, metrics, now, silent)
        new += self._silent(silent, now)
        return [number for number in [*new, *self._received(now)] if number is not None]

    def release(self, resources, now):
        """Ends the alerts of resources that were taken out of use."""
        for resource, metric, kind in [key for key in self.active if key[0] in resources]:
            number = self.active[resource, metric, kind]
            self._end(resource, metric, kind, now)
            self.store.update("alert", number, ended_by="out_of_use")

    def _maintenance(self, now):
        """Alerts that are still active when the announced work ends now belong to an incident."""
        self.planned = {}
        for row in self.store.rows("SELECT * FROM incidents_maintenance WHERE ended_by IS NULL AND held IS NULL AND since <= ?1"
                                   " AND until > ?1 ORDER BY number", now):
            self.planned |= dict.fromkeys(json.loads(row["resources"]), row["number"])
        found = []
        for (resource, _, _), number in self.active.items():
            alert, = self.store.alerts_numbered([number])
            if alert["maintenance"] and alert["incident"] is None and resource not in self.planned:
                self.store.update("alert", number, raised=now)
                found.append(number)
        return found

    def range(self, resource, name, metric, at, now):
        if metric.wear:
            return self.normals.range(self.run, resource, name, metric, at, now, save=True)
        key = resource, name
        if self.ranges.get(key, (None,))[0] != slot(at):
            self.ranges[key] = slot(at), normal_range(self.signals, self.run, resource, name, metric, at,
                                                      self.settings, now)
        return self.ranges[key][1]

    def _read(self, resource, name, metric, state, now):
        # Late readings belong to the history and to the trend, but raise no alert.
        fresh = now - self.settings["alert.missing_intervals"] * metric.interval
        if state.read < fresh:
            self.normals.forget(self.run, resource, normal=False)
        for reading in self.signals.readings(self.run, resource, name, max(state.read + 1, fresh), now):
            state.read = reading.at
            if reading.quality == BAD:
                continue
            state.good = reading.at
            if metric.shows in ("demand", "measure"):
                continue
            limits = self.range(resource, name, metric, reading.at, now)
            if limits is None:  # it stands still, or nothing is known: this shows neither a fault nor its end
                continue
            if metric.unsafe(reading.value):
                if (resource, name, "unsafe") in self.active:
                    self.store.update("alert", self.active[resource, name, "unsafe"], latest=reading.at)
                else:  # one reading is enough
                    yield self._start(resource, name, "unsafe", reading.at, now, value=reading.value,
                                      low=metric.safety_limit.get("low"), high=metric.safety_limit.get("high"))
            lasting = self.settings["alert.lasting_s"]
            outside = limits.outside(reading.value)
            if outside != state.outside:
                state.outside = outside
                state.crossings = [at for at in state.crossings if at > reading.at - self.settings["unstable.minutes"] * 60]
                state.crossings.append(reading.at)
                new = self._crossed(resource, name, state, limits, reading, now)
                if new:
                    yield new
            if outside:
                state.inside_since = None
                state.outside_since = reading.at if state.outside_since is None else state.outside_since
                state.outside_count += 1
                if state.outside_count >= 2 and reading.at - state.outside_since >= lasting:
                    kind = "out_of_range" if limits.usual else "over_limit"
                    if (resource, name, kind) in self.active:
                        self.store.update("alert", self.active[resource, name, kind], latest=reading.at)
                    else:
                        yield self._start(resource, name, kind, state.outside_since, now, value=reading.value,
                                          low=limits.low, high=limits.high)
            else:
                state.outside_since, state.outside_count = None, 0
                state.inside_since = reading.at if state.inside_since is None else state.inside_since
                if state.unstable:  # it ends only after a time without any crossing
                    lasting = self.settings["unstable.minutes"] * 60
                if reading.at - state.inside_since >= lasting:
                    state.unstable = False
                    for kind in ("out_of_range", "over_limit", "unsafe"):
                        self._end(resource, name, kind, reading.at, state.inside_since)

    def _crossed(self, resource, name, state, limits, reading, now):
        """Short crossings raise no alert, but many of them do: one, which is marked as unstable."""
        active = [number for (other, metric, kind), number in self.active.items()
                  if (other, metric) == (resource, name) and kind != "missing"]
        if state.unstable and active and state.outside:
            self.store.db.execute("UPDATE incidents_alert SET count = count + 1, latest = ? WHERE number = ?",
                                  (reading.at, active[0]))
        if state.unstable or len(state.crossings) < self.settings["unstable.crossings"]:
            return None
        state.unstable = True
        number = active[0] if active else None
        if number is None:
            kind = "out_of_range" if limits.usual else "over_limit"
            number = self._start(resource, name, kind, state.crossings[0], now, value=reading.value, low=limits.low,
                                 high=limits.high)
            self.store.db.execute("UPDATE incidents_alert SET unstable = 1, count = count + ? WHERE number = ?",
                                  ((len(state.crossings) + 1) // 2 - 1, self.active[resource, name, kind]))
            return number
        self.store.update("alert", number, unstable=1)
        return None

    def _decline(self, resource, metrics, now):
        """One alert for all metrics of a resource that slowly get worse together, whether the rule, the learned method or
        both warn. Its detail says which, and since when."""
        key = resource, None, "declining"
        if key in self.active and self.store.alerts_numbered([self.active[key]])[0]["ended"] is not None:
            del self.active[key]  # a worn part was replaced
        named, calm, present = self.normals.decline(self.run, resource, metrics, now)
        opinion = self.learned.opinion(self.run, resource, now) if present and resource not in self.out else None
        warns = opinion is not None and opinion["state"] == "warns"
        if named or warns:
            new = key not in self.active
            if new:
                yield self._start(*key, self._first(resource, now), now)
            if key in self.active:
                alert, = self.store.alerts_numbered([self.active[key]])
                before = alert["detail"] or {}
                detail = {"metrics": named or [present[name] for name in opinion["metrics"] if name in present],
                          "rule": before.get("rule") or (now if named else None), "learned": before.get("learned")}
                if warns and not detail["learned"]:
                    detail["learned"] = {name: opinion[name] for name in ("version", "runs")} | {"since": now}
                self.store.update("alert", alert["number"], latest=now, detail=json.dumps(detail))
                if not new and alone(before) and not alone(detail) and alert["incident"]:
                    self.store.update("alert", alert["number"], raised=now)
                    yield alert["number"]  # now the rule warns too, so the incident is judged again
        elif calm:
            self._end(*key, now)

    def _first(self, resource, now):
        """When the decline became visible: with the first alert of the resource that is still active."""
        numbers = [number for (other, metric, _), number in self.active.items() if other == resource and metric]
        return min((alert["started"] for alert in self.store.alerts_numbered(numbers)), default=now)

    def _silence(self, resource, metrics, now, whole):
        """One alert for each silent metric. Resources that are silent as a whole are added to whole."""
        silent, newest = {}, 0
        metrics = {name: metric for name, metric in metrics.items() if not metric.calculated}
        for name, metric in metrics.items():
            good = self.watched[resource, name].good
            newest = max(newest, good)
            if now - good >= self.settings["alert.missing_intervals"] * metric.interval:
                silent[name] = good + metric.interval
            else:
                self._end(resource, name, "missing", good)
        fastest = min(metric.interval for metric in metrics.values())
        if now - newest >= self.settings["alert.missing_intervals"] * fastest:
            whole[resource] = newest + fastest
            return
        self._end(resource, None, "missing", newest)
        self._heard(resource, newest)
        for name, since in silent.items():
            # Only when another metric went on sending; otherwise the whole resource may be silent.
            if newest >= since and (resource, name, "missing") not in self.active:
                yield self._start(resource, name, "missing", since, now)

    def _silent(self, silent, now):
        """One alert for all resources that are silent behind one collection point or one silent resource."""
        points = self.signals.points(self.run)
        lost = {point: [item for item in behind] for point, behind in points.items()
                if behind and all(item in silent for item in behind)}
        for point in points:
            if point not in lost:
                self._end(point, None, "missing", now)
        heads = {resource: point for point, behind in lost.items() for resource in behind}
        for resource in silent:
            if resource not in heads:
                heads[resource] = self._head(resource, silent)
        for resource, head in heads.items():
            while head in heads and heads[head] != head:
                head = heads[head]
            heads[resource] = head
        for head in sorted({*lost, *(head for resource, head in heads.items() if head == resource)}):
            behind = sorted(resource for resource, other in heads.items() if other == head and resource != head)
            since = min(silent[resource] for resource in (behind if head in lost else [head]))
            if (head, None, "missing") not in self.active:
                yield self._start(head, None, "missing", since, now)
            number = self.active[head, None, "missing"]
            alert, = self.store.alerts_numbered([number])
            # A resource that already has its own alert keeps it.
            added = {resource: [silent[resource], None] for resource in behind
                     if (resource, None, "missing") not in self.active and
                     alert["behind"].get(resource, [0, 0])[1] is not None}
            if added:
                self.store.update("alert", number, behind=json.dumps({**alert["behind"], **added}, sort_keys=True))

    def _head(self, resource, silent):
        """The silent resource that is farthest away on the failure paths to this one."""
        causes = self.paths.causes(resource)
        found = [other for other in causes if other in silent and (resource not in self.paths.causes(other)
                                                                   or other < resource)]
        return min(found, key=lambda other: (-len(causes[other]), other), default=resource)

    def _heard(self, resource, at):
        """A resource sends data again that was silent behind another one."""
        for (_, _, kind), number in self.active.items():
            if kind == "missing":
                alert, = self.store.alerts_numbered([number])
                if alert["behind"].get(resource, [0, 0])[1] is None:
                    alert["behind"][resource][1] = at
                    self.store.update("alert", number, behind=json.dumps(alert["behind"], sort_keys=True))

    def _received(self, now):
        """Alerts of other systems. They are single messages, so they have no duration."""
        for event in self.signals.events(self.run, "alert", None, now - 3600, now).items:
            if event.number not in self.received:
                self.received.add(event.number)
                number = self._start(event.resource, None, "received", event.at, now, event=event.number)
                self._end(event.resource, None, "received", now)
                yield number

    def _start(self, resource, metric, kind, started, now, **values):
        """The number of a new alert, or None when it is a known one or belongs to announced maintenance."""
        if resource in self.out:
            return None
        if resource in self.planned:
            return self._planned(resource, metric, kind, started, now, values)
        known = self.store.rows(
            "SELECT alert.number, incident.number AS incident, incident.state FROM incidents_alert AS alert JOIN incidents_incident AS incident"
            " ON incident.number = alert.incident WHERE alert.run = ? AND resource = ? AND metric IS ? AND kind = ?"
            " AND (incident.state = 'open' OR incident.state = 'closed' AND incident.closed_at >= ?)"
            " ORDER BY incident.state = 'open' DESC, incident.number DESC", self.run, resource, metric, kind,
            now - self.settings["again_minutes"] * 60)
        if known:
            number = known[0][0]
            if known[0]["state"] == "closed" and known[0]["incident"] not in self.again:
                self.again.append(known[0]["incident"])
            self.store.db.execute("UPDATE incidents_alert SET count = count + 1, ended = NULL, back = NULL, latest = ?"
                                  " WHERE number = ?", (now, number))
        else:
            number = self.store.add("alert", run=self.run, resource=resource, metric=metric, kind=kind,
                                    started=started, raised=now, latest=now, **values)
        self.active[resource, metric, kind] = number
        return None if known else number

    def _planned(self, resource, metric, kind, started, now, values):
        known = self.store.rows(
            "SELECT number FROM incidents_alert WHERE run = ? AND resource = ? AND metric IS ? AND kind = ?"
            " AND maintenance = ?", self.run, resource, metric, kind, self.planned[resource])
        if known:
            number = known[0][0]
            self.store.db.execute("UPDATE incidents_alert SET count = count + 1, ended = NULL, back = NULL, latest = ?"
                                  " WHERE number = ?", (now, number))
        else:
            number = self.store.add("alert", run=self.run, resource=resource, metric=metric, kind=kind, started=started,
                                    raised=now, latest=now, maintenance=self.planned[resource], **values)
        self.active[resource, metric, kind] = number
        return None

    def _end(self, resource, metric, kind, at, back=None):
        """back: when the metric was first in its range again."""
        number = self.active.pop((resource, metric, kind), None)
        if number is not None:
            self.store.update("alert", number, ended=at, back=at if back is None else back)
            alert, = self.store.alerts_numbered([number])
            if alert["behind"]:
                behind = {other: [since, until or at] for other, (since, until) in alert["behind"].items()}
                self.store.update("alert", number, behind=json.dumps(behind, sort_keys=True))
