"""Keeps the normal values of metrics that show wear, and judges declines and condition from them."""
import json

from . import wear
from .ranges import BAD, Range
from .store import dump
from .wear import DAY, HOUR

LATE = 3  # missing intervals after which a reading counts as missing


class Normals:
    def __init__(self, store, signals, settings):
        self.store, self.signals, self.settings = store, signals, settings
        self.known, self.hours = {}, {}

    @staticmethod
    def wearing(metrics):
        return {name: metric for name, metric in metrics.items() if metric.wear}

    def forget(self, run, resource, hours=True, normal=True):
        for kept, wanted in ((self.hours, hours), (self.known, normal)):
            for key in [key for key in kept if wanted and key[:2] == (run, resource)]:
                del kept[key]

    def _reader(self, run, resource, now):
        return lambda name, since, until: self.signals.readings(run, resource, name, since, until, now)

    def since(self, run, resource):
        """When the present parts began to run, as far as it is known. A standby begins when it replaces something."""
        found = self.store.rows(
            "SELECT max(at) FROM (SELECT at FROM incidents_replacement WHERE run = ?1 AND resource = ?2 UNION ALL"
            " SELECT since FROM incidents_use WHERE run = ?1 AND resource = ?2 AND state = 'in' AND until IS NULL)",
            run, resource)
        return found[0][0] or self.signals.run(run)["started"] - wear.LEARN_DAYS * DAY

    def normal(self, run, resource, name, metric, now, save=False):
        """The normal value, or None while it is being learned. It is learned again each hour until it is fixed."""
        if run in self.settings["fixed_runs"]:
            return None
        key = run, resource, name
        since, final, at = self.known.get(key, (None, None, None))
        if final and (final["fixed"] or at == now // HOUR):
            return final["content"]
        if key in self.known and at == now // HOUR:
            return None
        since = self.since(run, resource)
        rows = self.store.rows("SELECT * FROM incidents_normal WHERE run = ? AND resource = ? AND metric = ? AND since = ?",
                               run, resource, name, since)
        row = {**dict(rows[0]), "content": json.loads(rows[0]["content"])} if rows else None
        if not row or not row["fixed"]:
            until = min(now, since + wear.LEARN_DAYS * DAY)
            content = wear.learn(wear.Series(self._reader(run, resource, now), metric, name, since, until))
            if content:
                row = {"content": content, "fixed": now >= since + wear.LEARN_DAYS * DAY}
                if save:
                    self.store.db.execute("INSERT OR REPLACE INTO incidents_normal VALUES (?, ?, ?, ?, ?, ?, ?)",
                                          (run, resource, name, since, until, row["fixed"], dump(content)))
        if row and not row["fixed"]:
            self.hours.pop(key, None)  # they were compared with the earlier value
        self.known[key] = since, row, now // HOUR
        return row and row["content"]

    def range(self, run, resource, name, metric, at, now, save=False):
        """The normal range for the load at this time. None while the equipment stands still."""
        running = metric.wear.get("running")
        if running:
            runs = self._latest(run, resource, running["metric"], at, now)
            if runs is not None and not runs > running["above"]:
                return None
        normal, low = self.normal(run, resource, name, metric, now, save), metric.abnormal == "low"
        load = self._latest(run, resource, metric.wear["load"], at, now) if metric.wear.get("load") else 0
        if normal is None or load is None:
            if metric.limit is None:
                return None
            return Range(metric.limit if low else None, None if low else metric.limit, False)
        width = max(self.settings["history.width"] * normal["scatter"], metric.smallest_change)
        middle = wear.expected(normal, load)
        return Range(middle - width if low else None, None if low else middle + width, True)

    def _latest(self, run, resource, name, at, now):
        interval = self.signals.known[resource][name].interval
        found = [item.value for item in self.signals.readings(run, resource, name, at - LATE * interval, at, now)
                 if item.quality != BAD]
        return found[-1] if found else None

    # --- declines

    def _hours(self, run, resource, name, metric, normal, now, count=wear.SEEN_DAYS):
        """The excess of the full hours of the last days."""
        key = run, resource, name
        until, hours = self.hours.get(key, (0, {}))
        end = now // HOUR * HOUR
        since = max(until, end - count * DAY, self.since(run, resource))
        if since < end:
            series = wear.Series(self._reader(run, resource, now), metric, name, since + 1, end)
            hours = {hour: value for hour, value in hours.items() if hour > end - wear.SEEN_DAYS * DAY} \
                | wear.excess(series, normal)
            self.hours[key] = end, hours
        return hours

    def decline(self, run, resource, metrics, now):
        """(metrics that decline together, whether all of them are back to normal, every metric with its present value),
        judged at the last full hour."""
        declines, named, calm, end, present = False, [], True, now // HOUR * HOUR, {}
        for name, metric in self.wearing(metrics).items():
            normal = self.normal(run, resource, name, metric, now, save=True)
            if normal is None:
                continue
            hours, least = self._hours(run, resource, name, metric, normal, now), wear.clear(metric, normal)
            found = wear.days(hours, end)
            if found[0] is None:
                calm = False
                continue
            declines |= wear.declines(hours, end, least)
            calm &= found[0] < least / 2
            usual, sign = wear.expected(normal, normal["load"]), -1 if metric.abnormal == "low" else 1
            present[name] = {"metric": name, "normal": round(usual, 2), "value": round(usual + sign * found[0], 2),
                             "limit": metric.limit}
            if found[0] >= least / 2 and found[3] is not None and found[0] > found[3]:
                named.append(present[name])
        return named if declines else [], calm, present

    def changes(self, run, resource, metrics, end, now, ages, middle):
        """For each metric the change at several times before end, as a multiple of a clear change; or why it is unknown."""
        found = []
        for name, metric in metrics.items():
            normal = self.normal(run, resource, name, metric, now)
            if normal is None:
                return "learning"
            hours, least = self._hours(run, resource, name, metric, normal, now), wear.clear(metric, normal)
            values = [middle(hours, end - age) for age in ages]
            if None in values:
                return "missing"
            found.append([value / least for value in values])
        return found

    # --- condition

    def condition(self, run, resource, now, declining):
        """Value from 0 to 1 with the part of each metric, and the time left. declining: there is an active alert."""
        metrics, parts = self.wearing(self.signals.known[resource]), []
        for name, metric in metrics.items():
            parts.append({"metric": name, "unit": metric.unit, **self._part(run, resource, name, metric, now)})
        reasons = [part["reason"] for part in parts if part["reason"]]
        reason = next((item for item in ("standing", "missing", "learning", "no_limit") if item in reasons), None)
        left = [part.pop("left") for part in parts]
        value = None if reason else min(part["share"] for part in parts)
        result = {"resource": resource, "value": value, "reason": reason, "parts": parts, "left": None,
                  "no_estimate": None}
        usable = [(*item["days"], item["known"], item["readings"], part["metric"]) for part, item in zip(parts, left)
                  if item and item["days"]]
        if not declining or reason:
            result["no_estimate"] = "unknown" if reason else "no_decline"
        elif value == 0:
            result["no_estimate"] = "reached"
        elif not usable:
            result["no_estimate"] = "too_little"
        else:
            earliest, _, known, readings, name = min(usable, key=lambda item: item[0])
            latest = [item[1] for item in usable if item[1] is not None]
            result["left"] = {"earliest": now + round(earliest * DAY), "metric": name, "days": known, "readings": readings,
                              "latest": now + round(min(latest) * DAY) if latest else None}
        return result

    def _part(self, run, resource, name, metric, now):
        found = {"value": None, "normal": None, "limit": metric.limit, "share": None, "reason": None, "left": None,
                 "learned_days": None}
        read, interval = self._reader(run, resource, now), metric.interval
        day = wear.Series(read, metric, name, now - DAY, now)
        if day.stood:
            return {**found, "reason": "standing"}
        if not any(item.quality != BAD for item in read(name, now - LATE * interval, now)):
            return {**found, "reason": "missing"}
        normal = self.normal(run, resource, name, metric, now)
        if normal is None:
            return {**found, "reason": "learning", "learned_days": max(0, now - self.since(run, resource)) // DAY}
        if metric.limit is None:
            return {**found, "reason": "no_limit"}
        hours = self._hours(run, resource, name, metric, normal, now)
        last = wear.days(hours, now // HOUR * HOUR)
        if last[0] is None:
            running = metric.wear.get("running")
            runs = running and self._latest(run, resource, running["metric"], now, now)
            return {**found, "reason": "standing" if runs is not None and not runs > running["above"] else "missing"}
        load = sum(item[1] for item in day.found) / len(day.found) if day.found else normal["load"]
        usual = wear.expected(normal, load)
        room = day.sign * (metric.limit - usual)
        least, worse = wear.clear(metric, normal), max(0, last[0])
        share = round(min(1, max(0, 1 - worse / room)), 2) if room > 0 else 0
        known = wear.days_of_decline(last, least)
        left = {"known": known, "days": wear.time_left(last, room - last[0], least),
                "readings": len(wear.Series(read, metric, name, now - known * DAY, now).found)} \
            if last[0] >= least / 2 else None
        return {**found, "value": round(usual + day.sign * last[0], 2), "normal": round(usual, 2), "share": share,
                "left": left}

    def replaced(self, run, resource, at, part, work_order, person, recorded):
        """What the equipment shows from now on belongs to the new part. The earlier normal values are kept."""
        self.store.add("replacement", run=run, resource=resource, at=at, part=part, work_order=work_order,
                       person=person, recorded=recorded)
        self.forget(run, resource)
