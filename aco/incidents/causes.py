"""Ranks the possible causes of an incident from stored records of one window."""
import statistics

from .ranges import lasting, normal_range, slot

SHOWN = 3  # candidates, and records of one kind for each candidate


class Analysis:
    """Uses only what had arrived by the end of the window, so that it can be repeated."""

    def __init__(self, signals, paths, settings, run, alerts, until):
        self.signals, self.paths, self.settings, self.run, self.until = signals, paths, settings, run, until
        self.alerts = alerts
        self.first = min(alert["started"] for alert in alerts)
        self.since = self.first - round(settings["incident.look_back_s"])
        self.started, self.behind, self.heads = {}, set(), {}
        for alert in alerts:
            self.started[alert["resource"]] = min(alert["started"], self.started.get(alert["resource"], until))
            for resource, (since, _) in alert["behind"].items():  # silent too, but without an alert of its own
                if since <= until:
                    self.heads.setdefault(alert["resource"], set()).add(resource)
                    self.behind.add(resource)
                    self.started[resource] = min(since, self.started.get(resource, until))
        # Several signs over days explain each other, without any other resource.
        self.declining = {alert["resource"] for alert in alerts if alert["kind"] == "declining"}
        # So does a resource that reports a fault itself.
        self.stated = {alert["resource"] for alert in alerts if self._reports(alert)}
        self.ranges, self.demand, self.evidence = {}, {}, {}

    def _reports(self, alert):
        return alert["kind"] != "missing" and alert["metric"] \
            and self.signals.known[alert["resource"]][alert["metric"]].shows in ("state", "alarm", "report", "load")

    def result(self):
        self.slower = self._slower()
        ranked = sorted((self._candidate(resource) for resource in self._possible()),
                        key=lambda item: (-item["score"], item["distance"], item["reach"], item["criticality"],
                                          item["resource"]))
        confidence = self._confidence(ranked)
        top = ranked[:SHOWN]
        for candidate in top:
            candidate["kind"] = self._kind(candidate["resource"])
            self._support(candidate)
            candidate["against"] = self._against(candidate)
        first = top[0]
        trigger = self._trigger(first["resource"])
        unknown = confidence < self.settings["confidence.unknown_below"]
        return {
            "confidence": confidence,
            "result": "unknown" if unknown else
                      "to_confirm" if confidence < self.settings["confidence.confirm_below"] else "likely",
            "candidates": top,
            "trigger": trigger,
            "next_check": self._next_check(first, ranked) if unknown else None,
            "ruled_out": [item for item in map(self._ruled_out, self.excluded) if item],
            "ranges": [{"resource": resource, "metric": metric, "from": start, "low": found.low, "high": found.high,
                        "usual": found.usual} for (resource, metric, start), found in sorted(self.ranges.items())
                       if found],
        }

    # --- candidates

    def _possible(self):
        """Alerting resources and common causes, except resources that are known to be normal."""
        reached = {}
        for resource in self.started:
            for cause in self.paths.causes(resource):
                reached[cause] = reached.get(cause, 0) + 1
        measured = self.signals.expected(self.run)
        common = {cause for cause, count in reached.items() if count > 1 and cause not in self.started}
        self.excluded = sorted(common & measured.keys())
        return sorted(set(self.started) | (common - measured.keys()))

    def _candidate(self, resource):
        affected = self.paths.affected(resource)
        explained = [other for other in self.started if other != resource
                     and (other in affected or other in self.heads.get(resource, ()))]
        others = len(self.started) - (resource in self.started)
        logs = self.signals.events(self.run, "log", resource, self.since, self.until).only(
            lambda event: event.content["level"] != "info")
        traces = self.signals.events(self.run, "trace", resource, self.first, self.until)
        shares = {
            "explains": len(explained) / others if others else float(resource in self.declining | self.stated),
            "abnormal": resource in self.started,
            "first": self.started.get(resource, self.until + 10**6) - self.first <= self.settings["incident.first_s"],
            "logs": logs.state == "found",
            "traces": resource == self.slower,
        }
        points = {part: round(self.settings[f"points.{part}"] * share, 3) for part, share in shares.items()}
        return {
            "resource": resource, "score": round(sum(points.values()), 2), "points": points,
            "criticality": self.signals.resources[resource]["criticality"],
            "distance": round(sum(len(affected.get(other, " ")) for other in explained) / len(explained), 2) if explained else 0,
            "reach": len(affected),  # a cause that would affect much more than what is abnormal is less likely
            "explained": explained, "measured": resource in self.signals.expected(self.run),
            "checks": [{"kind": kind, "state": answer.state, "sources": answer.sources}
                       for kind, answer in (("log", logs), ("trace", traces))]}

    def _slower(self):
        """The resource in which requests spend most of their extra time, or None."""
        spans = self.signals.events(self.run, "trace", None, self.since, self.until).items
        own = {span.id: span.content["duration_ms"] for span in spans}
        for span in spans:
            if span.content["parent"] in own:
                own[span.content["parent"]] -= span.content["duration_ms"]
        before, after = {}, {}
        for span in spans:
            (before if span.at < self.first else after).setdefault(span.resource, []).append(own[span.id])
        extra = {resource: statistics.median(after[resource]) - statistics.median(before[resource])
                 for resource in sorted(before.keys() & after.keys())}
        extra = {resource: value for resource, value in extra.items() if value > 0}
        # Less than the usual time again is no slowdown, only noise.
        slowest = max(extra, key=extra.get, default=None)
        if slowest is None or extra[slowest] < statistics.median(before[slowest]):
            return None
        return slowest if extra[slowest] > sum(extra.values()) / 2 else None

    def _confidence(self, ranked):
        lead = ranked[0]["score"] - ranked[1]["score"] if len(ranked) > 1 else 1
        return round(max(0, ranked[0]["score"] - max(0, self.settings["confidence.lead"] - lead)), 2)

    # --- kind of cause

    def _range(self, resource, name, metric, at, kept=None):
        """kept: where the range is kept; the ranges of the result by default, which the pages draw."""
        kept, key = self.ranges if kept is None else kept, (resource, name, slot(at))
        if key not in kept:
            kept[key] = normal_range(self.signals, self.run, resource, name, metric, at, self.settings, self.until)
        return kept[key]

    def _high_demand(self, resource):
        """The first reading of a demand that stays above its normal range, or None."""
        if resource not in self.demand:
            self.demand[resource] = None
            for name, metric in self.signals.expected(self.run).get(resource, {}).items():
                if metric.shows == "demand" and self.demand[resource] is None:
                    readings = self.signals.readings(self.run, resource, name, self.first - 300, self.until)
                    self.demand[resource] = lasting(
                        readings, lambda at, n=name, m=metric: self._range(resource, n, m, at),
                        self.settings["alert.lasting_s"])
        return self.demand[resource]

    def _kind(self, resource):
        alerts = [alert for alert in self.alerts if alert["resource"] == resource]
        metrics = self.signals.known[resource]
        if any(alert["kind"] != "missing" and alert["metric"] and metrics[alert["metric"]].shows == "state"
               for alert in alerts):
            return "failed"
        if any(alert["kind"] != "missing" and alert["metric"] and metrics[alert["metric"]].shows == "alarm"
               for alert in alerts):
            return "alarm"
        if any(alert["kind"] != "missing" and alert["metric"] and metrics[alert["metric"]].shows == "report"
               for alert in alerts):
            return "reported"
        if not alerts:
            return "silent" if resource in self.behind else "not_measured"
        if resource in self.declining:
            return "declining"
        if all(alert["kind"] == "missing" for alert in alerts):
            return "silent"
        if any(alert["metric"] and metrics[alert["metric"]].shows == "load" for alert in alerts):
            return "overloaded"
        for other in [resource, *sorted(self.paths.affected(resource))]:
            reading = self._high_demand(other)
            if reading:
                self._record(resource, "reading", [other, reading.metric, reading.at],
                             {"resource": other, "metric": reading.metric, "at": reading.at, "value": reading.value,
                              "demand": True})
                # The demand only adds to what a change of the resource itself may have done.
                return "degraded" if self._changed(resource) else "overloaded"
        return "degraded"

    def _changed(self, resource):
        """Whether the resource itself was changed shortly before its first sign."""
        since = self.first - round(self.settings["incident.look_back_s"])
        return resource in self.started and bool(
            self.signals.events(self.run, "change", resource, since, self.started[resource], self.until).items)

    # --- evidence

    def _record(self, candidate, kind, record, detail):
        """The same record counts once, however often it is found."""
        self.evidence[candidate, kind, str(record)] = detail

    def _support(self, candidate):
        resource = candidate["resource"]
        for alert in self.alerts:
            if alert["resource"] == resource:
                self._record(resource, "alert", alert["number"],
                             {name: alert[name] for name in ("number", "metric", "kind", "started", "low", "high")})
                if alert["metric"] and alert["kind"] != "missing":
                    for reading in self.signals.readings(self.run, resource, alert["metric"], alert["started"],
                                                         alert["started"], self.until):
                        self._record(resource, "reading", [resource, reading.metric, reading.at],
                                     {"resource": resource, "metric": reading.metric, "at": reading.at,
                                      "value": reading.value, "demand": False})
        logs = self.signals.events(self.run, "log", resource, self.since, self.until)
        for event in [item for item in logs.items if item.content["level"] != "info"][:SHOWN]:
            self._record(resource, "log", event.number, {"number": event.number, "at": event.at, **event.content})
        if resource == self.slower:
            spans = self.signals.events(self.run, "trace", resource, self.first, self.until).items
            span = max(spans, key=lambda item: (item.content["duration_ms"], -item.number))
            self._record(resource, "trace", span.number, {"number": span.number, "at": span.at, **span.content})
        for other in candidate["explained"]:
            path = self.paths.affected(resource).get(other)
            if path is None:  # only its data arrives through this resource
                continue
            self._record(resource, "path", [resource, *(step[1] for step in path)],
                         {"start": resource, "steps": [{"relation": kind, "id": there} for kind, there in path]})

    def _against(self, candidate):
        """Records that argue against a candidate. They give no points: the ranking stays as it is."""
        resource, found = candidate["resource"], []
        affected, own = self.paths.affected(resource), self.started.get(resource)
        if own is not None:
            earlier = sorted((self.started[other], other) for other in candidate["explained"]
                             if other in affected and self.started[other] < own - self.settings["incident.first_s"])
            found += [{"kind": "later", "resource": other, "at": at, "own": own,
                       "alerts": self._alerts_of(other)} for at, other in earlier[:SHOWN]]
        alone = [other for other in sorted(self.started) if other != resource and other not in candidate["explained"]]
        if alone:
            found.append({"kind": "unexplained", "resources": alone[:SHOWN], "count": len(alone),
                          "alerts": [number for other in alone[:SHOWN] for number in self._alerts_of(other)]})
        return found

    def _alerts_of(self, resource):
        return [alert["number"] for alert in self.alerts if alert["resource"] == resource]

    def _ruled_out(self, resource):
        """A common cause that is measured and stayed normal, with its newest readings, or None.
        Missing, uncertain or bad readings never rule a resource out, nor does a metric without a normal range."""
        readings, kept = [], {}
        for name, metric in self.signals.expected(self.run)[resource].items():
            found = self.signals.readings(self.run, resource, name, self.since, self.until, self.until)
            if not found or any(item.quality for item in found):
                return None
            judged = [(item, self._range(resource, name, metric, item.at, kept)) for item in found]
            judged = [(item, limits) for item, limits in judged if limits]
            if any(limits.outside(item.value) for item, limits in judged):
                return None
            if judged:
                item, limits = judged[-1]
                readings.append({"metric": name, "at": item.at, "value": item.value, "low": limits.low,
                                 "high": limits.high})
        return {"resource": resource, "readings": readings} if readings else None

    def _trigger(self, resource):
        """A change shortly before. It gives no points and never makes a cause more certain."""
        since = self.first - round(self.settings["incident.look_back_s"])
        answer = self.signals.events(self.run, "change", None, since, self.first, self.until)
        near = {resource, *self.paths.causes(resource)}
        fitting = [event for event in answer.items if event.resource in near]
        if fitting:
            change = max(fitting, key=lambda event: (event.resource == resource, event.at, event.number))
            detail = {"number": change.number, "at": change.at, "resource": change.resource,
                      **change.content}
            self._record(resource, "change", change.number, detail)
            return {"state": "found", "change": detail, "sources": answer.sources}
        return {"state": "none" if answer.readable else "unknown", "change": None, "sources": answer.sources}

    def _next_check(self, first, ranked):
        for check in first["checks"]:
            if check["state"] == "failed" and check["sources"]:  # equipment has no logs or traces at all
                return {"check": check["kind"], "resource": first["resource"]}
        hidden = [item for item in ranked if not item["measured"] and item["explained"]]
        if hidden:
            best = min(hidden, key=lambda item: (-len(item["explained"]), item["distance"], item["reach"],
                                                  item["resource"]))
            return {"check": "inspect", "resource": best["resource"]}
        return {"check": "inspect", "resource": first["resource"]}
