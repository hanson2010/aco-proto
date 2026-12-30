"""What other areas and the command line may use of the incidents."""
import json
from pathlib import Path

from ..pkg import times
from ..pkg.errors import Refused, problem
from ..pkg.files import read_numbers
from . import flights, grouping
from .advice import repair_advice
from .alerts import Watcher, alone
from .availability import Availability, read_targets
from .causes import Analysis
from .experience import ALIKE, CAUTION, suggest
from .failures import read_failures
from .knowledge import Knowledge
from .learned import BLOCK, BLOCKS, LOOK, Learned, block, seen
from .normals import Normals
from .priority import LEVELS, priority
from .ranges import BAD, normal_range
from .store import Store, dump
from .supplies import Supplies
from .telling import Telling
from .wear import declines

SETTINGS = ("history.days", "history.minutes_around", "history.least_days", "history.least_values", "history.width",
            "alert.lasting_s", "alert.missing_intervals", "incident.group_s", "incident.window_s",
            "incident.look_back_s", "incident.first_s", "incident.similar_share", "points.explains", "points.abnormal",
            "points.first", "points.logs", "points.traces", "confidence.unknown_below", "confidence.confirm_below",
            "confidence.lead")
PRIORITY_SETTINGS = ("first_message_s", "take_minutes.P0", "take_minutes.P1", "take_minutes.P2", "again_minutes",
                     "unstable.crossings", "unstable.minutes")


def read_settings(catalogue):
    problems = []
    settings = read_numbers(Path(catalogue) / "analysis.json", SETTINGS, problems)
    settings |= read_numbers(Path(catalogue) / "priorities.json", PRIORITY_SETTINGS, problems)
    if problems:
        raise Refused(*problems)
    return settings


class Incidents:
    EARLIER = {"caution": CAUTION, "alike": ALIKE}  # how earlier incidents count, for the help page

    def __init__(self, database, catalogue, graph, signals, create=False):
        self.settings, self.catalogue = read_settings(catalogue), Path(catalogue)
        targets = read_targets(catalogue, graph.types.resources)
        self.graph, self.signals, self.paths, self.people = graph, signals, graph.paths(), graph.people
        self.store = Store(database, create=create)
        self.settings["fixed_runs"] = {row["run"] for row in self.store.rows("SELECT run FROM incidents_fixed")}
        self.watchers, self._services = {}, {}
        self.normals = Normals(self.store, signals, self.settings)
        self.wearing = {resource for resource, metrics in signals.known.items() if self.normals.wearing(metrics)}
        self.knowledge = Knowledge(self.store, signals, self.normals, self.settings)
        self.availability = Availability(self.store, signals, targets, graph.zone)
        self.telling = Telling(self.store, self.people, signals.resources, self.settings)
        try:
            self.supplies = Supplies(self.store, signals, self.people, catalogue)
            self.learned = Learned(self.store, signals, self.normals, catalogue, graph.types.resources)
        except Refused:
            self.store.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.store.close()

    # --- analysis

    def step(self, run, now):
        """Looks at everything that has arrived by now."""
        if run not in self.watchers:
            self.watchers[run] = Watcher(self.store, self.signals, self.settings, run, self.paths, self.normals,
                                         self.learned)
            for row in self.store.rows("SELECT content FROM incidents_watch WHERE run = ?", run):
                self.watchers[run].restore(json.loads(row["content"]))
        keep = []
        with self.store.change():
            new = self.watchers[run].step(now)
            for number in self.watchers[run].again:
                self._open_again(number, now)
            changed = grouping.group(self.store, self.paths, run, new, now, self.settings["incident.group_s"],
                                     self.wearing, self._second)
            worn = {alert["incident"] for alert in self.store.alerts_numbered(new) if alert["resource"] in self.wearing}
            for incident in self.store.open(run):
                if incident["window_closed"]:
                    if incident["number"] in worn:  # wear shows its signs one after the other
                        keep.append(self._analyse(incident, now))
                    continue
                end = incident["opened"] + round(self.settings["incident.window_s"])
                if now >= end:  # rank once more with everything the window contains
                    self.store.update("incident", incident["number"], window_closed=1)
                if now >= end or incident["number"] in changed:
                    keep.append(self._analyse(incident, min(now, end)))
            for incident in self.store.open(run):
                self._compare(incident, now)
            judged = self.availability.judge(run, now)
            self._rank(run, now)
        for events, readings in keep:
            self.signals.keep(run, events, readings)
        # Messages belong to another area, so they are sent when everything here is stored.
        for incident in self.store.open(run):
            self.telling.look(incident, now)
        if judged:
            self._warn(run, now)
        self.supplies.step(run, now)

    def _second(self, incident, alert):
        """Whether an alert shows a second cause: its resource was changed after the incident began, and the first cause
        cannot explain it through any path."""
        if incident["analysis"] is None or alert["kind"] == "missing":
            return False
        cause = incident["cause"] or json.loads(self._analysis(incident)["content"])["candidates"][0]["resource"]
        return alert["resource"] != cause and alert["resource"] not in self.paths.affected(cause) and bool(self.signals.events(
            incident["run"], "change", alert["resource"], incident["first"] + 1, alert["started"], alert["raised"]).items)

    def present_settings(self):
        return {name: value for name, value in self.settings.items() if name != "fixed_runs"}

    def begin(self, run, used_before, fixed=False):
        """used_before: service -> minutes of downtime that were used in its period before the run. fixed: only fixed limits."""
        if fixed:
            self.store.db.execute("INSERT INTO incidents_fixed VALUES (?)", (run,))
            self.settings["fixed_runs"].add(run)
        self.availability.begin(run, used_before)

    def _open_again(self, number, now):
        incident = self.store.incident(number)
        self.store.update("incident", number, state="open", again=incident["again"] + 1, since=now, told=None,
                          taken_by=None, taken_at=None, escalated=0, closed_by=None, closed_at=None, recovery=None)
        self.store.event(number, now, "again")

    def services_of(self, resource):
        """Airport services that a failure of this resource can affect, with their criticality."""
        if resource not in self._services:
            types = self.graph.types.resources
            self._services[resource] = {
                other: self.signals.resources[other]["criticality"] for other in self.paths.affected(resource)
                if types[other.split(":")[1]].get("airport_service")}
        return self._services[resource]

    def failing(self, run, services, now):
        """Those of the services that are failing now. Services without measurements are not among them."""
        return {service for service in services if self.availability.failing(run, service, now)}

    def _rank(self, run, now):
        """The priority only rises while an incident is open."""
        opened = self.store.open(run)
        short = self.availability.short(run) if opened else ()
        for incident in opened:
            number, alerts = incident["number"], self.store.alerts(incident["number"])
            if incident["priority"] is None:
                self.store.event(number, now, "opened")
                key = {(alert["resource"], alert["metric"], alert["kind"]) for alert in alerts}
                earlier = [row["incident"] for row in self.store.rows(
                    "SELECT incident, resource, metric, kind FROM incidents_alert JOIN incidents_incident AS incident"
                    " ON incident.number = incident WHERE incident.run = ? AND state = 'closed' AND incident < ?"
                    " ORDER BY incident", run, number) if (row["resource"], row["metric"], row["kind"]) in key]
                self.store.update("incident", number, since=now, earlier=max(earlier, default=None))
            services = {service: criticality for alert in alerts
                        for service, criticality in self.services_of(alert["resource"]).items()}
            failing = self.failing(run, services, now)
            found, why = priority({service: (criticality, service in failing)
                                   for service, criticality in sorted(services.items())},
                                  [self.signals.resources[alert["resource"]] for alert in alerts], short,
                                  bool(incident["urgent"]), any(alert["kind"] == "unsafe" for alert in alerts))
            if incident["priority"] is None or LEVELS.index(found) < LEVELS.index(incident["priority"]):
                self.store.event(number, now, "priority", before=incident["priority"], after=found, why=why)
                self.store.update("incident", number, priority=found, why=dump(why))

    def _warn(self, run, now):
        """Services without an open incident whose allowance will not last."""
        short = self.availability.short(run)
        short -= {service for incident in self.store.open(run) for alert in self.store.alerts(incident["number"])
                  for service in self.services_of(alert["resource"])}
        if short:
            self.telling.allowance(run, short, self.availability.period(min(short), now)[0], now)

    def save(self, run):
        """Stores what is needed to go on with the run in another start of the program."""
        self.store.db.execute("INSERT OR REPLACE INTO incidents_watch VALUES (?, ?)",
                              (run, dump(self.watchers[run].saved())))

    def _analyse(self, incident, until):
        alerts = [alert for alert in self.store.alerts(incident["number"]) if alert["raised"] <= until]
        analysis = Analysis(self.signals, self.paths, self.settings, incident["run"], alerts, until)
        result = analysis.result()
        number = self.store.add("analysis", incident=incident["number"], since=analysis.since, until=until,
                                alerts=dump([alert["number"] for alert in alerts]), content=dump(result))
        self.store.update("incident", incident["number"], analysis=number)
        for (resource, kind, record), detail in analysis.evidence.items():
            self.store.add("evidence", analysis=number, resource=resource, kind=kind, record=record,
                           detail=dump(detail))
        events = [detail["number"] for (_, kind, _), detail in analysis.evidence.items()
                  if kind in ("log", "trace", "change")]
        readings = [(alert["resource"], alert["metric"], analysis.first - 300, until)
                    for alert in alerts if alert["metric"]]
        readings += [(detail["resource"], detail["metric"], detail["at"], detail["at"])
                     for (_, kind, _), detail in analysis.evidence.items() if kind == "reading"]
        return events, readings

    def _compare(self, incident, now):
        """Looks for the failure of the confirmed cause, otherwise of the first-ranked one."""
        content = json.loads(self._analysis(incident)["content"])
        self.knowledge.look(incident, incident["cause"] or content["candidates"][0]["resource"], now)

    def repeat(self, number):
        """Ranks the causes of an incident again from its stored window."""
        row = self._analysis(self.store.incident(number))
        alerts = self.store.alerts_numbered(json.loads(row["alerts"]))
        run = self.store.incident(number)["run"]
        return json.loads(dump(Analysis(self.signals, self.paths, self.settings, run, alerts, row["until"]).result()))

    def _analysis(self, incident):
        return dict(self.store.rows("SELECT * FROM incidents_analysis WHERE number = ?", incident["analysis"])[0])

    # --- recovery

    def open(self, run):
        """Open incidents: number, newest analysis, time of the newest alert, confirmed cause, and the
        (resource, metric) beyond a safety limit."""
        found = []
        for row in self.store.open(run):
            alerts = self.store.alerts(row["number"])
            found.append({"number": row["number"], "analysis": row["analysis"], "window_closed": bool(row["window_closed"]),
                          "raised": max((alert["raised"] for alert in alerts), default=row["opened"]),
                          "confirmed": row["cause"], "again": row["again"], "doubt": row["doubt"],
                          "checked": self.checked(row["number"]),
                          "unsafe": sorted({(alert["resource"], alert["metric"]) for alert in alerts
                                            if alert["kind"] == "unsafe"})})
        return found

    def current(self, number):
        """The number of the incident that a merged one now belongs to, otherwise its own."""
        incident = self.store.incident(number)
        return self.current(incident["merged_into"]) if incident["merged_into"] else number

    def run_of(self, number):
        return self.store.incident(number)["run"]

    def merged(self, run, number):
        """The numbers of the incidents that were merged into this one."""
        return [row["number"] for row in self.store.rows(
            "SELECT number FROM incidents_incident WHERE run = ? AND merged_into IS NOT NULL", run)
            if self.current(row["number"]) == number]

    def points(self, number):
        """Every metric that raised an alert of the incident."""
        found = set()
        for alert in self.store.alerts(number):
            if alert["metric"]:
                found.add((alert["resource"], alert["metric"]))
            elif alert["kind"] == "missing":
                found |= {(resource, name) for resource in (alert["resource"], *alert["behind"])
                          for name, metric in self.signals.known[resource].items() if not metric.calculated}
        return sorted(found)

    def recovery(self, number, began, since, until, expected=None):
        """Whether everything that raised an alert is normal from since to until.

        expected: readings of a rehearsal; otherwise those of the run count, and its alerts since the action began.
        """
        run, alerts = self.store.incident(number)["run"], self.store.alerts(number)
        now, found, count = self.signals.run(run)["now"], {point: [] for point in self.points(number)}, 0
        if expected is None:
            for resource, name in found:
                found[resource, name] = [(item.at, item.value) for item in self.signals.readings(
                    run, resource, name, since + 1, until) if item.quality != BAD]
        else:
            for resource, name, at, value in expected:
                found[resource, name].append((at, value))
        outside = missing = 0
        for (resource, name), readings in found.items():
            metric = self.signals.known[resource][name]
            count += len(readings)
            missing += len(readings) < (until - since) // metric.interval
            for at, value in readings:
                limits = self.normals.range(run, resource, name, metric, at, now) if metric.wear else \
                    normal_range(self.signals, run, resource, name, metric, at, self.settings, now)
                outside += bool(limits and limits.outside(value))
        result = {"readings": count, "outside": outside, "missing": missing}
        if expected is None:
            result["active"] = sum(alert["ended"] is None for alert in alerts)
            result["new"] = sum(alert["raised"] > began for alert in alerts)
        return {"recovered": count > 0 and not any(result[name] for name in result if name != "readings"), **result}

    def recovered(self, number, action, out=()):
        """Closes the incident after a verified action: its number and name. out: resources that it took out of use."""
        with self.store.change():
            incident = self.store.incident(number)
            if incident["state"] == "open":
                now = self.signals.run(incident["run"])["now"]
                if out:
                    self.watchers[incident["run"]].release(out, now)
                self.store.update("incident", number, state="closed", recovery=dump(action), closed_at=now)
                self.store.event(number, now, "closed")

    def change_use(self, run, out, into, action):
        """An action replaced resources by others. What stands still then raises no alert."""
        now = self.signals.run(run)["now"]
        with self.store.change():
            for state, resources in (("out", out), ("in", into)):
                for resource in resources:
                    self.store.add("use", run=run, resource=resource, state=state, since=now, action=action)
                    self.normals.forget(run, resource)

    def change_back(self, run, action):
        now = self.signals.run(run)["now"]
        with self.store.change():
            for row in self.store.rows("SELECT * FROM incidents_use WHERE run = ? AND action = ? AND until IS NULL",
                                       run, action):
                self.store.update("use", row["number"], until=now)
                self.normals.forget(run, row["resource"])

    def replacing(self, run):
        """Resources that are in use instead of others."""
        return self.store.in_use(run, "in")

    def close_window(self, number):
        """An action begins. What follows no longer shows the fault, so the causes stay as they are."""
        self.store.update("incident", number, window_closed=1)

    def mark_urgent(self, number):
        self.store.update("incident", number, urgent=1)

    # --- condition

    def condition(self, run, resource=None):
        """The condition of all equipment whose wear is watched, or of one."""
        if resource is not None:
            if resource not in self.signals.known:
                raise Refused(problem("refused.unknown_resource", id=resource))
            if resource not in self.wearing:
                raise Refused(problem("refused.no_wear", id=resource))
        now, found = self.signals.run(run)["now"], []
        watched = self.signals.expected(run)
        for other in [resource] if resource else sorted(self.wearing & set(watched)):
            active = self.store.rows("SELECT 1 FROM incidents_alert WHERE run = ? AND resource = ? AND kind = 'declining'"
                                     " AND ended IS NULL", run, other)
            item = self.normals.condition(run, other, now, bool(active))
            if item["left"]:
                item["left"] |= {name: times.text(item["left"][name]) for name in ("earliest", "latest")}
            item["replaced"] = [{"at": times.text(row["at"]), "part": row["part"], "work_order": row["work_order"]}
                                for row in self.store.rows("SELECT * FROM incidents_replacement WHERE run = ?"
                                                           " AND resource = ? ORDER BY number", run, other)]
            if resource is not None:
                item["learned"], item["advice"] = self.learned.opinion(run, other, now), self.advice(run, other)
            found.append(item)
        return found

    def advice(self, run, resource):
        """Whether to keep watching a worn resource, to inspect or to repair it, and when. None while nothing warns."""
        active = self.store.rows("SELECT detail FROM incidents_alert WHERE run = ? AND resource = ? AND kind = 'declining'"
                                 " AND ended IS NULL ORDER BY number DESC LIMIT 1", run, resource)
        if not active:
            return None
        now, detail = self.signals.run(run)["now"], json.loads(active[0]["detail"] or "{}")
        found = repair_advice(self.signals, self.learned.settings["repair"], run, resource, now,
                              detail["learned"]["since"] if alone(detail) else None,
                              self.normals.condition(run, resource, now, True))
        return found | {name: times.text(found[name]) for name in ("at", "until", "by") if found.get(name)}

    def _learned(self, incident, cause, alerts):
        """What the learned method says about the cause of an incident. None if it has no part in it."""
        detail = next((alert["detail"] for alert in alerts if alert["kind"] == "declining" and alert["detail"]
                       and alert["resource"] == cause), None)
        if detail is None:
            return None
        warning, opinion = detail.get("learned"), None
        if incident["state"] == "open" and not warning:
            opinion = self.learned.opinion(incident["run"], cause, self.signals.run(incident["run"])["now"])
        if not warning and not opinion:
            return None
        return {"warning": warning and {**warning, "since": times.text(warning["since"])}, "alone": alone(detail),
                "opinion": opinion}

    def use_version(self, number, person):
        """Puts a version of the learned method into use. None stops the one in use."""
        person = self.people.need(person, "manage", "learned", number)
        self.learned.use(number, person, times.stamp(times.utc_now()))

    def replaced(self, run, resource, part, work_order, person):
        """A worn part was replaced: normal values are learned again and the decline has ended."""
        now = self.signals.run(run)["now"]
        with self.store.change():
            self.normals.replaced(run, resource, now, part, work_order, person, times.stamp(times.utc_now()))
            self.store.db.execute("UPDATE incidents_alert SET ended = ?, back = ? WHERE run = ? AND resource = ?"
                                  " AND kind = 'declining' AND ended IS NULL", (now, now, run, resource))

    # --- descriptions of failures and findings

    def load_failures(self, person, folder=None):
        """Replaces all descriptions, or none when anything is wrong with one of them."""
        person = self.people.need(person, "data", "load-failures", folder)
        return self.knowledge.load(read_failures(folder or self.catalogue / "failures", self.signals.metrics.types), person)

    def failures(self):
        return self.knowledge.list()

    def failure(self, name):
        return self.knowledge.show(name)

    def suggested(self, number, resource):
        """The failure of this resource that fits an incident best, as a work order shows it, or None."""
        match = self.knowledge.match(self.current(number))
        if not match or match["resource"] != resource or not match["fits"]:
            return None
        return {name: match["fits"][0][name] for name in ("failure", "version", "name", "part", "steps", "checks")}

    def finding(self, number):
        return self.knowledge.finding(self.current(number))

    def findings(self, resource):
        """What can be stated as found on site."""
        return self.knowledge.names(resource.split(":")[1])

    def found(self, number, resource, found, work_order, note, person):
        number = self.current(number)
        self.knowledge.found(number, resource, found, work_order, note, person,
                             self.signals.run(self.store.incident(number)["run"])["now"])

    # --- reference cases

    def learn(self, number, text):
        """Keeps an incident as a reference case. Later ones find it by its cause and its alerts; it changes no scores."""
        signature = self._signature(self.store.incident(number))
        with self.store.change():
            return self.store.add("failure_mode", incident=number, type=signature["cause"][0],
                                  kind=signature["cause"][1], text=dump(text),
                                  alerts=dump(sorted(signature["alerts"])))

    def _known(self, incident, mine):
        found = []
        for row in self.store.rows("SELECT * FROM incidents_failure_mode WHERE incident < ? ORDER BY number",
                                   incident["number"]):
            alerts = {tuple(item) for item in json.loads(row["alerts"])}
            if mine["cause"] == (row["type"], row["kind"]) and self._share(mine["alerts"], alerts):
                found.append({"number": row["number"], "incident": row["incident"], "text": json.loads(row["text"])})
        return found

    def _share(self, one, other):
        """The share of alerts in common, or 0 when it is too small to be similar."""
        share = len(one & other) / max(len(one), len(other))
        return share if share >= self.settings["incident.similar_share"] else 0

    # --- reading

    def list(self, run):
        return [self._summary(dict(row)) for row in self.store.rows(
            "SELECT * FROM incidents_incident WHERE run = ? ORDER BY number", run)]

    def _summary(self, incident):
        content = json.loads(self._analysis(incident)["content"])
        first = content["candidates"][0]
        alerts = self.store.alerts(incident["number"])
        return {"number": incident["number"], "run": incident["run"], "state": incident["state"],
                "opened": times.text(incident["opened"]), "first": times.text(incident["first"]),
                "merged_into": incident["merged_into"], "alerts": len(alerts),
                "resources": len({alert["resource"] for alert in alerts}), **self._certainty(incident, content),
                "confidence": content["confidence"], "cause": first["resource"], "cause_kind": first["kind"],
                "confirmed": self._confirmed(incident), "urgent": bool(incident["urgent"]),
                "priority": incident["priority"], "taken_by": incident["taken_by"],
                "escalated": incident["escalated"] > 1}

    def _certainty(self, incident, content):
        """A cause that the LLM doubts with evidence, or that staff ruled out on site, needs a person, like one that the
        rules are not sure of."""
        doubt = None if incident["cause"] else json.loads(incident["doubt"] or "null")
        out = not incident["cause"] and content["candidates"][0]["resource"] in self.checked(incident["number"])
        return {"result": "to_confirm" if (doubt or out) and content["result"] == "likely" else content["result"], "doubt": doubt}

    def peaks(self, run):
        """What belongs to the same flight peak, the one that lasts at the first sign or expected time: overloads and circuits
        near their limit. They stay separate.
        """
        def seconds(text):
            return int(times.parse(text).timestamp())

        found = {}
        items = [("incidents", item["number"], item["first"]) for item in self.list(run)
                 if item["state"] != "merged" and item["result"] != "unknown"
                 and (item["confirmed"] or {"kind": item["cause_kind"]})["kind"] == "overloaded"]
        items += [("circuits", item["resource"], item["expected"]) for item in self.supplies.list(run)]
        for name, value, text in items:
            at = seconds(text)
            since = self.signals.peak_since(run, at)
            if since is not None:
                place = found.setdefault(since, {"incidents": [], "circuits": []})[name]
                if value not in place:
                    place.append(value)
        return [{"since": times.text(since), **parts} for since, parts in sorted(found.items())]

    def _peak(self, incident):
        """The flight peak of this incident with the advice that belongs to it, or None."""
        run = incident["run"]
        found = next((item for item in self.peaks(run) if incident["number"] in item["incidents"]), None)
        return found and {**found, "supplies": [item for item in self.supplies.list(run) if item["resource"] in found["circuits"]]}

    @staticmethod
    def _confirmed(incident):
        return None if not incident["cause_by"] else {
            "cause": incident["cause"], "kind": incident["cause_kind"], "by": incident["cause_by"],
            "at": times.text(incident["cause_at"]), "agreement": incident["cause_agreement"]}

    def show(self, number):
        incident = self.store.incident(number)
        if incident["state"] == "merged":
            return self._summary(incident)
        row = self._analysis(incident)
        content, evidence = json.loads(row["content"]), {}
        for item in self.store.rows("SELECT * FROM incidents_evidence WHERE analysis = ? ORDER BY rowid", row["number"]):
            detail = json.loads(item["detail"])
            for name in ("at", "started"):
                if name in detail:
                    detail[name] = times.text(detail[name])
            evidence.setdefault(item["resource"], []).append({"kind": item["kind"], **detail})
        for candidate in content["candidates"]:
            candidate["evidence"] = evidence.get(candidate["resource"], [])
            for item in candidate.get("against", ()):  # analyses before 2026-12-17 have none
                for name in ("at", "own"):
                    if name in item:
                        item[name] = times.text(item[name])
        content.setdefault("ruled_out", [])
        for item in content["ruled_out"]:
            for reading in item["readings"]:
                reading["at"] = times.text(reading["at"])
        if content["trigger"]["change"]:
            content["trigger"]["change"]["at"] = times.text(content["trigger"]["change"]["at"])
        for item in content["ranges"]:
            item["from"] = times.text(item["from"])
        alerts = self.store.alerts(number)
        cause = incident["cause"] or content["candidates"][0]["resource"]
        return {**self._summary(incident), **content, **self._certainty(incident, content), "since": times.text(row["since"]),
                "until": times.text(row["until"]), "closed_by": incident["closed_by"],
                "closed_at": times.text(incident["closed_at"]),
                "recovery": json.loads(incident["recovery"] or "null"), "analysis": row["number"],
                "affected": self._affected(alerts),
                **self._urgency(incident, alerts), "similar": self._similar(incident),
                "failure_modes": self._known(incident, self._signature(incident)),
                "failure": self.knowledge.match(number), "finding": self.knowledge.finding(number),
                "same_model": self.knowledge.of_model(number, cause),
                "peak": self._peak(incident), "beside": incident["beside"], "learned": self._learned(incident, cause, alerts),
                "advice": self.advice(incident["run"], cause) if incident["state"] == "open" else None,
                "energy": self._energy(incident, cause), "reserve": self._reserve(incident, alerts), "nearby": self._nearby(incident, alerts),
                "alerts": [{**{name: alert[name] for name in ("number", "resource", "metric", "kind", "count", "value",
                                                              "low", "high", "ended_by")},
                            "unstable": bool(alert["unstable"]), "behind": sorted(alert["behind"]),
                            **({"declining": alert["detail"]["metrics"]} if alert["detail"] else {}),
                            **{name: times.text(alert[name]) for name in ("started", "raised", "latest", "back",
                                                                                 "ended")}}
                           for alert in alerts]}

    def _energy(self, incident, cause):
        """Why a chiller needs more energy, while its incident is open."""
        if incident["state"] != "open" or self.signals.resources[cause]["type"] != "chiller":
            return None
        return self.signals.cooling.shares(incident["run"], cause, self.signals.run(incident["run"])["started"])

    def _reserve(self, incident, alerts):
        """What runs on reserve power while the incident is open, with the minutes left."""
        found, run = [], incident["run"]
        for resource in sorted({alert["resource"] for alert in alerts}):
            names = self.graph.types.resources[resource.split(":")[1]].get("reserve")
            if not names or incident["state"] != "open":
                continue
            active, left = (self._latest(run, resource, names[name]) for name in ("active", "left"))
            if active:
                behind = [other for other in self.paths.affected(resource)
                          if self.inside(other, self.signals.resources[resource]["location"])]
                found.append({"resource": resource, "minutes": None if left is None else round(left), "behind": sorted(behind)})
        return found

    def _latest(self, run, resource, metric):
        now, known = self.signals.run(run)["now"], self.signals.known[resource].get(metric)
        found = known and self.signals.readings(run, resource, metric, now - 3 * known.interval, now)
        return found[-1].value if found else None

    def _nearby(self, incident, alerts):
        """For a fire alarm: what else is abnormal in its area. It may be the cause or a result of the fire."""
        areas = {self.signals.resources[alert["resource"]]["location"] for alert in alerts
                 if alert["kind"] != "missing" and self.alarms(alert["resource"])}
        if not areas:
            return []
        mine = {alert["resource"] for alert in alerts}
        return [{"resource": row["resource"], "metric": row["metric"], "value": row["value"], "incident": row["incident"],
                 "since": times.text(row["started"])} for row in self.store.rows(
            "SELECT resource, metric, value, incident, min(started) AS started FROM incidents_alert WHERE run = ?"
            " AND metric IS NOT NULL AND kind <> 'missing' AND (ended IS NULL OR ended >= ?) GROUP BY resource, metric"
            " ORDER BY started", incident["run"], incident["first"])
            if row["resource"] not in mine and any(self.inside(row["resource"], area) for area in areas)]

    def alarms(self, resource):
        """Metrics of this resource that report an alarm for the area in which it is."""
        return [name for name, metric in self.signals.known[resource].items() if metric.shows == "alarm"]

    def inside(self, resource, area):
        """Whether a resource is in an area, or in a room or at a gate of it."""
        while resource is not None and resource != area:
            resource = (self.signals.resources.get(resource) or {}).get("location")
        return resource is not None

    def watched_areas(self, run):
        """Area -> alarm, normal or unknown, for every area whose alarm panel sends data in this run."""
        found = {}
        for resource in self.signals.expected(run):
            area = self.signals.resources[resource]["location"]
            if area and self.alarms(resource):
                state = self.state(run, resource).replace("abnormal", "alarm")
                found[area] = max(state, found.get(area, state), key=("normal", "unknown", "alarm").index)
        return found

    @staticmethod
    def _affected(alerts):
        """The worst state that each resource had: silent resources are unknown, not failed."""
        states = {}
        for alert in alerts:
            silent = alert["kind"] == "missing"
            for other in alert["behind"]:
                states.setdefault(other, "unknown")
            states[alert["resource"]] = "unknown" if silent and states.get(alert["resource"]) != "abnormal" \
                else "abnormal"
        return [{"resource": resource, "state": state} for resource, state in sorted(states.items())]

    def state(self, run, resource):
        """normal, abnormal or unknown, by the alerts that have not ended."""
        if resource not in self.signals.known:
            raise Refused(problem("refused.unknown_resource", id=resource))
        active = [row["kind"] for row in self.store.rows(
            "SELECT kind FROM incidents_alert WHERE run = ? AND resource = ? AND ended IS NULL", run, resource)]
        if any(kind != "missing" for kind in active):
            return "abnormal"
        behind = any(json.loads(row["behind"]).get(resource) for row in self.store.rows(
            "SELECT behind FROM incidents_alert WHERE run = ? AND ended IS NULL AND behind IS NOT NULL", run)
            if json.loads(row["behind"]).get(resource, [0, 0])[1] is None)
        return "unknown" if active or behind or resource not in self.signals.expected(run) else "normal"

    def _urgency(self, incident, alerts):
        """Priority with its reasons, affected services, what happened so far, and the figures about noise."""
        run, services = incident["run"], {}
        if incident["priority"]:
            now = min(self.signals.run(run)["now"], incident["closed_at"] or 2**62)
            for alert in alerts:
                for service, criticality in self.services_of(alert["resource"]).items():
                    services[service] = criticality
            failing = self.failing(run, services, now)
            services = [{"service": service, "name": self.signals.resources[service]["name"],
                         "criticality": criticality, "state": "failing" if service in failing else "at_risk",
                         "minutes": self._minutes(incident, service)
                         if "measured_by" in self.availability.services.get(service, {}) else None}
                        for service, criticality in sorted(services.items(), key=lambda item: (item[1], item[0]))]
        return {"why": json.loads(incident["why"] or "[]"), "services": list(services), "again": incident["again"],
                "earlier": incident["earlier"], "taken_at": times.text(incident["taken_at"]),
                "events": [{"number": row["number"], "at": times.text(row["at"]), "kind": row["kind"],
                            "person": row["person"], **row["detail"]} for row in self.store.events(incident["number"])],
                "noise": self._noise(alerts, self.people.sent(incident=incident["number"]), 1),
                "maintenance": self._announced(incident, alerts)}

    def flights(self, number):
        """The flights that the incident affects or could affect, with their expected passengers."""
        incident = self.store.incident(number)
        run, now = incident["run"], self.signals.run(incident["run"])["now"]
        alerts, closed = self.store.alerts(number), incident["closed_at"]
        services = {service for alert in alerts for service in self.services_of(alert["resource"])}
        periods = {service: [(max(since, incident["first"]), until)
                             for since, until in self.availability.unavailable(run, service) if until > incident["first"]]
                   for service in services}
        if closed is None:
            for service in self.failing(run, services, now):
                periods[service].append((now, None))
        return flights.affected(self.signals, self.paths, run, alerts, periods, closed, now)

    def _announced(self, incident, alerts):
        """Maintenance during the incident on a resource that can affect it. Its alerts are not part of the incident."""
        near = {cause for alert in alerts for cause in (alert["resource"], *self.paths.causes(alert["resource"]))}
        return [{"number": item["number"], "resources": sorted(near & set(item["resources"])), "note": item["note"]}
                for item in self.maintenance() if near & set(item["resources"])
                and times.parse(item["since"]).timestamp() <= incident["latest"]
                and times.parse(item["until"]).timestamp() > incident["first"]]

    def _minutes(self, incident, service):
        """Unavailable minutes of a service while the incident was open."""
        since, until = incident["first"] // 60 * 60, incident["closed_at"] or 2**62
        return sum(max(0, min(end, until) - max(begin, since)) for begin, end in
                   self.availability.unavailable(incident["run"], service)) // 60

    @staticmethod
    def _noise(alerts, messages, incidents):
        messages = [item for item in messages if not item["reason"].startswith("order:")]  # those are about work, not about alerts
        escalations = [item for item in messages if item["reason"].startswith("escalated")]
        return {"received": sum(alert["count"] + len(alert["behind"]) for alert in alerts), "combined": len(alerts),
                "incidents": incidents, "messages": len(messages) - len(escalations),
                "people": len({item["person"] for item in messages}), "escalations": len(escalations)}

    def noise(self, run):
        """The figures of a whole run. Alerts under announced maintenance belong to no incident."""
        alerts = [self.store._alert(row) for row in self.store.rows("SELECT * FROM incidents_alert WHERE run = ?", run)]
        incidents = [item for item in self.store.rows("SELECT state FROM incidents_incident WHERE run = ?", run)
                     if item["state"] != "merged"]
        return {"run": run, **self._noise(alerts, self.people.sent(run=run), len(incidents)),
                "maintenance": sum(alert["incident"] is None for alert in alerts)}

    def services(self, run):
        """Availability of every measured service, with the incidents that used its minutes."""
        found = []
        for service in self.availability.services:
            spans = self.availability.unavailable(run, service)
            used_by = [row["number"] for row in self.store.rows(
                "SELECT * FROM incidents_incident WHERE run = ? AND state <> 'merged' ORDER BY number", run)
                if self._minutes(dict(row), service) and any(service in self.services_of(alert["resource"])
                                                             for alert in self.store.alerts(row["number"]))]
            found.append({**self.availability.summary(run, service), "incidents": used_by if spans else []})
        return found

    def _similar(self, incident):
        mine, result = self._signature(incident), []
        for row in self.store.rows("SELECT * FROM incidents_incident WHERE state = 'closed' AND number < ?"
                                   " ORDER BY number DESC", incident["number"]):
            other = self._signature(dict(row))
            common, share = mine["alerts"] & other["alerts"], self._share(mine["alerts"], other["alerts"])
            if mine["cause"] and mine["cause"] == other["cause"] and share:
                result.append({"number": row["number"], "run": row["run"], "cause_type": mine["cause"][0],
                               "cause_kind": mine["cause"][1], "share": round(share, 2),
                               "alerts": [list(item) for item in sorted(common)],
                               "recovery": json.loads(row["recovery"] or "null"), "origin": self._origin(row)})
        return result

    @staticmethod
    def needs_person(shown):
        """Whether a person has to find the cause of an incident, as show gives it: the rules are not sure of it, or only
        the learned method found it. An alarm has no cause to confirm."""
        return shown["state"] == "open" and not shown["confirmed"] and shown["cause_kind"] != "alarm" and (
            shown["result"] != "likely" or bool(shown["learned"] and shown["learned"]["alone"]))

    def suggestion(self, number):
        """The cause that the ranking and earlier incidents together point to, with its reasons. None when the cause is
        confirmed, the incident is not open, or staff ruled out every possible cause on site. Earlier incidents count when a person confirmed their cause, or an action
        on it was verified."""
        incident = self.store.incident(number)
        if incident["state"] != "open" or incident["cause"]:
            return None
        content, mine, cases = json.loads(self._analysis(incident)["content"]), self._signature(incident), []
        for row in self.store.rows("SELECT * FROM incidents_incident WHERE state = 'closed' AND number < ?"
                                   " AND (cause IS NOT NULL OR recovery IS NOT NULL) ORDER BY number", number):
            share = self._share(mine["alerts"], self._signature(dict(row))["alerts"])
            cause = row["cause"] or json.loads(self._analysis(row)["content"])["candidates"][0]["resource"]
            if share and cause in self.signals.known:
                cases.append({"number": row["number"], "resource": cause, "share": share})
        found = suggest(content["candidates"], [item["resource"] for item in content.get("ruled_out", ())], cases, self.checked(number))
        if found is None:
            return None
        change, match = content["trigger"]["change"], self.knowledge.match(number)
        return {**found, "changed": times.text(change["at"]) if change and change["resource"] == found["cause"] else None,
                "failure": match["fits"][0]["name"] if match and match["fits"] and match["resource"] == found["cause"] else None}

    @staticmethod
    def _origin(incident):
        """How the cause of an incident was found: against or in agreement with the ranking, confirmed before
        agreement was recorded, or not confirmed."""
        if not incident["cause_by"]:
            return "unconfirmed"
        return {"first": "agreed", "other": "against", "outside": "against"}.get(incident["cause_agreement"],
                                                                                   "confirmed")

    def _signature(self, incident):
        """Type and kind of the cause, when it is confirmed or likely, and the alerts by type and metric."""
        summary = self._summary(incident)
        confirmed = summary["confirmed"]
        cause = (confirmed["cause"], confirmed["kind"]) if confirmed else \
            (summary["cause"], summary["cause_kind"]) if summary["result"] == "likely" else None
        return {"cause": cause and (cause[0].split(":")[1], cause[1]),
                "alerts": {(alert["resource"].split(":")[1], alert["metric"] or alert["kind"])
                           for alert in self.store.alerts(incident["number"])}}

    # --- escalation

    def escalated(self, number=None, run=None, area=None):
        """Whether the incident was escalated to the duty manager, or any open one of a run, in the area of an alarm if one is given."""
        if run is None:
            return bool(number) and self.store.incident(self.current(number))["escalated"] > 1
        return any(row["escalated"] > 1 and (area is None or any(self.alarms(alert["resource"]) and self.inside(alert["resource"], area)
                                                                 for alert in self.store.alerts(row["number"])))
                   for row in self.store.open(run))

    def escalate(self, number, order, now):
        """A work order of the incident is so late that the duty manager decides about the incident now."""
        number = self.current(number)
        incident = self.store.incident(number)
        if incident["state"] == "open" and incident["escalated"] < 2:
            self.telling.escalate(number, 2, now, order=order)

    # --- decisions of people

    def _decided_by(self, number, person, request):
        person = self.people.need(person, "work", request, number, escalated=self.escalated(number))
        incident = self.store.incident(number)
        if incident["state"] != "open":
            raise Refused(problem(f"refused.incident_{incident['state']}", number=str(number)))
        return incident, person, self.signals.run(incident["run"])["now"]

    def confirm_cause(self, number, resource, person):
        incident, person, now = self._decided_by(number, person, "confirm-cause")
        self._confirm(incident, resource, person, now)

    def confirm_checked(self, number, resource, person):
        """The cause that an engineer found on site. The right to close the work order was checked, and is enough for it."""
        incident = self.store.incident(number)
        self._confirm(incident, resource, person, self.signals.run(incident["run"])["now"])

    def _confirm(self, incident, resource, person, now):
        number = incident["number"]
        with self.store.change():
            if resource not in self.signals.known:
                raise Refused(problem("refused.unknown_resource", id=resource))
            ranked = json.loads(self._analysis(incident)["content"])["candidates"]
            kinds = {item["resource"]: item["kind"] for item in ranked}
            agreement = "first" if resource == ranked[0]["resource"] else "other" if resource in kinds else "outside"
            self.store.update("incident", number, cause=resource, cause_kind=kinds.get(resource, "degraded"),
                              cause_by=person, cause_at=now, cause_agreement=agreement)
            self._compare(self.store.incident(number), now)
            self._take(self.store.incident(number), person, now)

    def note_check(self, number, kind, resource, person):
        """Staff were sent to check a cause on site (check_sent), or found that it is not the cause (ruled_out)."""
        self.store.event(number, self.signals.run(self.store.incident(number)["run"])["now"], kind, person, resource=resource)

    def checked(self, number):
        """The resources that staff ruled out as the cause on site."""
        return tuple(sorted({json.loads(row["detail"])["resource"] for row in self.store.rows(
            "SELECT detail FROM incidents_event WHERE incident = ? AND kind = 'ruled_out'", number)}))

    def need_confirmation(self, number, resource, kind, use):
        """The LLM suggested another cause with evidence. use: number of this suggestion in the records of the LLM."""
        with self.store.change():
            if self.store.incident(number)["state"] == "open":
                self.store.update("incident", number, doubt=dump({"resource": resource, "kind": kind, "use": use}))

    def close(self, number, person, note=None):
        incident, person, now = self._decided_by(number, person, "close")
        with self.store.change():
            blocked, active = self._closing(incident)
            if blocked:
                raise Refused(*blocked)
            for alert in active:
                self.store.update("alert", alert["number"], ended=now, ended_by="run_ended")
            self.store.update("incident", number, state="closed", closed_by=person, closed_at=now)
            self.store.event(number, now, "closed", person, **({"note": note.strip()} if (note or "").strip() else {}))

    def why_not_close(self, number):
        """What would refuse closing this open incident now, without closing it, so that pages can say so in advance.
        Rights are not checked here."""
        return self._closing(self.store.incident(number))[0]

    def _closing(self, incident):
        """The problems that refuse closing, and the alerts that closing ends."""
        active = [alert for alert in self.store.alerts(incident["number"]) if alert["ended"] is None]
        # once a run has ended, no readings can end its alerts: closing ends them
        if active and self.signals.run(incident["run"])["ended"] is None:
            return [problem("refused.alerts_active", number=str(incident["number"]), count=len(active),
                            resources=sorted({alert["resource"] for alert in active}))], active
        return [], active

    def take(self, number, person):
        """A person looks after the incident, so that it is not escalated."""
        incident, person, now = self._decided_by(number, person, "take")
        with self.store.change():
            if incident["taken_by"]:
                raise Refused(problem("refused.incident_taken", number=str(number), person=incident["taken_by"]))
            self._take(incident, person, now)

    def _take(self, incident, person, now):
        if not incident["taken_by"]:
            self.store.update("incident", incident["number"], taken_by=person, taken_at=now)
            self.store.event(incident["number"], now, "taken", person)

    def note_action(self, number, kind, action, name, person=None, advice=None):
        """Something happened to an action of the incident. Whoever decides about one looks after the incident."""
        with self.store.change():
            incident = self.store.incident(self.current(number))
            now = self.signals.run(incident["run"])["now"]
            self.store.event(incident["number"], now, "action", person, action=action, did=kind, name=name,
                             **({"advice": advice} if advice else {}))
            if person and incident["state"] == "open":
                self._take(incident, person, now)

    def note_refusal(self, number, runbook, person):
        """Somebody asked for something that only people on site may do."""
        run = self.store.incident(number)["run"]
        self.store.event(number, self.signals.run(run)["now"], "refused", person, runbook=runbook)

    def report(self, run, service, text, person):
        """Adds a reported problem to the most urgent open incident that affects the service. Its number or None."""
        found = [row for row in self.store.open(run) if any(
            service in self.services_of(alert["resource"]) for alert in self.store.alerts(row["number"]))]
        if not found:
            return None
        number = min(found, key=lambda row: (row["priority"] or "P3", row["number"]))["number"]
        self.store.event(number, self.signals.run(run)["now"], "reported", person, service=service, text=text)
        return number

    # --- announced maintenance

    def maintenance(self):
        """Every announced maintenance."""
        return [{**{name: row[name] for name in ("number", "note", "person", "recorded", "ended_by")},
                 "resources": json.loads(row["resources"]), **{name: times.text(row[name]) for name in ("since", "until")}}
                for row in self.store.rows("SELECT * FROM incidents_maintenance ORDER BY number")]

    def announce(self, resources, since, until, note, person):
        """since and until: seconds. Returns the number of the maintenance."""
        person = self.people.need(person, "work", "maintenance", ", ".join(resources))
        unknown = [item for item in resources if item not in self.signals.resources]
        if unknown:
            raise Refused(*(problem("refused.unknown_resource", id=item) for item in unknown))
        if not (note or "").strip():
            raise Refused(problem("refused.no_note"))
        if until <= since:
            raise Refused(problem("refused.bad_span"))
        return self.store.add("maintenance", resources=dump(sorted(set(resources))), since=since, until=until,
                              note=note.strip(), person=person, recorded=times.stamp(times.utc_now()))

    def end_maintenance(self, number, person):
        person = self.people.need(person, "work", "maintenance", number)
        found = self.store.rows("SELECT * FROM incidents_maintenance WHERE number = ?", number)
        if not found or found[0]["ended_by"]:
            raise Refused(problem("refused.no_maintenance", number=str(number)))
        self.store.update("maintenance", number, ended_by=person)

    # --- notifications

    def choose(self, person, priorities=None, services=None, systems=None):
        """Checks the services and systems of a choice, then stores it."""
        resources, types = self.signals.resources, self.graph.types.resources
        unknown = [item for item in services or () if item not in resources or
                   not types[resources[item]["type"]].get("airport_service")]
        unknown += [item for item in systems or () if item not in ("IT", "MEC", "APT", *types, *resources)]
        if unknown:
            raise Refused(*(problem("refused.unknown_system", id=item) for item in unknown))
        self.people.choose(person, priorities, services, systems)
