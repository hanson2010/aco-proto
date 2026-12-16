"""The data of every page. Names and sentences are in the language of the reader; what people and systems wrote stays as it is."""
import contextlib
import sqlite3
import threading

from ..actions.service import OPEN, Actions
from ..assistant.service import Assistant
from ..collection.service import Collection
from ..graph.service import Graph
from ..incidents.service import Incidents
from ..people.service import PRIORITIES, RIGHTS, ROLES, VIEWS, People
from ..pkg import times
from ..pkg.cli import Lines
from ..pkg.errors import Refused, problem
from ..pkg.words import Words, simulated_time
from ..reviews.service import FIGURES, Reviews
from ..signals.service import Signals
from ..simulation.service import Simulation
from .diagram import diagram
from .plans import read_plans
from .timeline import steps, timeline

AHEAD, BEFORE = 90 * 60, 15 * 60  # seconds of flights in the overview
POINTS = 400  # of a line in a chart
CHARTS = 6  # for one incident
AROUND = 20 * 60  # seconds in a chart before the first alert and after the last


class Areas:
    """The services of all areas, open for one request."""

    def __init__(self, database, catalogue, t, stack):
        place = database, catalogue
        self.graph = stack.enter_context(Graph(*place))
        self.signals = stack.enter_context(Signals(*place, self.graph))
        self.incidents = stack.enter_context(Incidents(*place, self.graph, self.signals))
        self.actions = stack.enter_context(Actions(*place, self.graph, self.signals, self.incidents))
        self.collection = stack.enter_context(Collection(*place, self.graph, self.signals))
        self.simulation = stack.enter_context(Simulation(*place, self.graph, self.signals, self.incidents, self.actions, self.collection))
        self.reviews = stack.enter_context(Reviews(*place, self.graph, self.signals, self.incidents, self.actions, self.simulation))
        self.assistant = stack.enter_context(Assistant(*place, self.graph, self.signals, self.incidents, self.actions,
                                                       self.simulation, self.reviews))
        screen = Lines(t)
        screen.zone = self.graph.zone
        self.t, self.words, self.people = t, Words(self.signals, screen), self.graph.people


class Views:
    def __init__(self, database, catalogue, runs):
        self.place, self.runs, self.lock = (database, catalogue), runs, threading.Lock()
        # One connection stays open: it sees every change that others make.
        self.conditions = None, []  # what it was found for, and the result: after some days of readings it takes seconds
        self.watch = sqlite3.connect(database, check_same_thread=False, isolation_level=None)
        self.pages = {"names": self._names, "overview": self._overview, "incidents": self._incidents, "incident": self._incident,
                      "resource": self._resource, "maintenance": self._maintenance,
                      "reviews": self._reviews, "simulation": self._simulation, "settings": self._settings}

    def close(self):
        self.watch.close()

    # --- who asks

    def people(self, t):
        with People(self.place[0]) as people:
            return {"people": [{**item, "role_name": t(f"people.role_{item['role']}")} for item in people.list()],
                    "rights": {role: [right for right, least in RIGHTS.items() if ROLES.index(role) >= ROLES.index(least)]
                               for role in ROLES}, "texts": t.texts("web")}

    def need(self, person, right="see", request="web"):
        with People(self.place[0]) as people:
            people.need(person, right, request)

    def set_own(self, values, person):
        view = values.get("view") if values.get("view") in VIEWS else None
        with People(self.place[0]) as people:
            people.set_own(person, values.get("language"), view)
        return {}

    def page(self, name, values, person, t):
        with contextlib.ExitStack() as stack:
            return self.pages[name](Areas(*self.place, t, stack), values, person)

    def state(self, person):
        """A number that changes with every change in the database, the background run, and the unread messages of the person."""
        return {"change": self._change(), "run": self.runs.state(), "ran": self._ran(), "unread": self._unread(person)}

    def _unread(self, person):
        with self.lock:
            try:
                return self.watch.execute("SELECT count(*) FROM people_message WHERE person = ? AND read IS NULL",
                                          ((person or "").strip(),)).fetchone()[0]
            except sqlite3.OperationalError:  # no tables yet
                return 0

    def _change(self):
        with self.lock:
            return self.watch.execute("PRAGMA data_version").fetchone()[0]

    def _ran(self):
        """Whether there is a run at all: the pages that show one are hidden before the first."""
        with self.lock:
            try:
                return bool(self.watch.execute("SELECT EXISTS (SELECT 1 FROM simulation_run)").fetchone()[0])
            except sqlite3.OperationalError:  # no tables yet
                return False

    def _condition(self, areas, run):
        about = self._change(), run
        if self.conditions[0] != about:
            self.conditions = about, areas.incidents.condition(run)
        return self.conditions[1]

    @staticmethod
    def _run(areas, values):
        """The run that a page is about, or None when there is none yet."""
        wish = values.get("run")
        if wish is not None and not wish.isdecimal():
            raise Refused(problem("refused.unknown_run", run=wish))
        runs = areas.simulation.runs()
        if wish is None and not runs:
            return None
        found = areas.signals.run(None if wish is None else int(wish))
        about = next((item for item in runs if item["run"] == found["number"]), None)
        titles = areas.simulation.scenarios()
        return {"number": found["number"], "now": times.text(found["now"]), "started": times.text(found["started"]), "at": found["now"],
                "state": about and about["state"], "scenario": about and about["scenario"],
                "title": about and areas.t.content(titles.get(about["scenario"], about["scenario"]))}

    def _names(self, areas, values, person):
        t, types = areas.t, areas.graph.types.resources
        try:
            plans, refused = read_plans(self.place[1], areas.signals.resources, t), []
        except Refused as refusal:  # the pages work without plans
            plans, refused = [], [t(key, **found) for key, found in refusal.problems]
        return {"offset": areas.graph.zone.utcoffset(None).total_seconds(),
                "resources": {name: [t.content(item["name"]), item["type"], item["criticality"], item["location"]]
                              for name, item in areas.signals.resources.items()},
                "types": {name: [t.content(item["name"]), item["domain"], item.get("airport_service", False)] for name, item in types.items()},
                "metrics": {kind: {name: [t.content(item["name"]), item["unit"]] for name, item in found.items()}
                            for kind, found in areas.signals.metrics.types.items()},
                "plans": plans, "plans_refused": refused,
                "served_by": {name: areas.graph.serving(name) for name, item in areas.signals.resources.items()  # for the business plan
                              if types[item["type"]].get("airport_service")}}

    # --- overview

    @staticmethod
    def _open(areas, run):
        return [areas.incidents.show(item["number"]) for item in areas.incidents.list(run) if item["state"] == "open"]

    @staticmethod
    def _states(areas, run, found):
        """Resource -> abnormal, normal or unknown; service -> failing or at_risk; everything behind a known cause."""
        services, behind = {}, set()
        for incident in found:
            for item in incident["services"]:
                if services.get(item["service"]) != "failing":
                    services[item["service"]] = item["state"]
            if incident["result"] != "unknown" or incident["confirmed"]:
                behind |= set(areas.signals.paths.affected((incident["confirmed"] or incident)["cause"]))
        states = {name: areas.incidents.state(run, name) for name in areas.signals.known}
        return states, services, sorted(name for name in behind if states.get(name) != "abnormal")

    @staticmethod
    def _waiting(areas, run):
        """The actions about which people can decide."""
        numbers = areas.actions.waiting(run)
        return [{"number": item["number"], "incident": item["incident"], "name": areas.t.content(item["name"]), "cause": item["cause"],
                 "setting": not item["incident"]} for item in areas.actions.list(run) if item["number"] in numbers]

    @staticmethod
    def _limits(areas, run):
        """People and power against their limits: value, highest expected value and limit. The most critical comes first."""
        found, content = [], areas.t.content
        for item in areas.incidents.crowding.areas(run):
            if item["limit"]:
                values = [value["value"] for value in item["forecast"]["values"]]
                found.append({"resource": item["area"], "unit": "people", "value": item.get("people"), "limit": item["limit"],
                              "highest": max(values, default=None), "queue": item.get("queue"), "waiting": item.get("waiting_time"),
                              "measures": [content(text) for text in item["advice"]["measures"]] if item["advice"] else []})
        for item in areas.incidents.supplies.show(run):
            found.append({"resource": item["resource"], "unit": "%", "value": item["present"], "limit": 100, "limit_kw": item["limit_kw"],
                          "highest": item["highest"] and item["highest"]["share"],
                          "measures": [content(text) for text in item["advice"]["measures"]] if item["advice"] else []})
        return sorted(found, key=lambda item: -max(item["value"] or 0, item["highest"] or 0) / item["limit"])

    def _overview(self, areas, values, person):
        run = self._run(areas, values)
        if run is None:
            return {"run": None}
        number = run["number"]
        found = self._open(areas, number)
        states, services, behind = self._states(areas, number, found)
        flights, effect, each = [], {}, {}
        for incident in found:
            found_flights = areas.incidents.flights(incident["number"])["flights"]
            own = [item for item in found_flights if item["effect"] == "affected"]
            each[incident["number"]] = {"flights": len(own), "passengers": sum(item["passengers"] for item in own)}
            for item in found_flights:
                if item["number"] not in effect or item["effect"] == "affected":
                    effect[item["number"]] = item
        if areas.signals.flights.plan(number):
            for item in areas.signals.flights.between(number, run["at"] - BEFORE, run["at"] + AHEAD):
                flights.append({**areas.signals.flights.shown(item, run["at"]), "pier": areas.signals.resources[item["gate"]]["location"],
                                "effect": effect.get(item["number"], {}).get("effect")})
        affected = [item for item in effect.values() if item["effect"] == "affected"]
        availability = {item["service"]: {key: item[key] for key in ("target", "allowance", "used", "remaining")}
                        for item in areas.incidents.services(number) if item["measured"]}  # this month, of the business view
        incidents = [{**item, **each[item["number"]]} for item in self._short(areas, found)]
        return {"run": run, "incidents": incidents, "waiting": self._waiting(areas, number), "states": states,
                "services": services, "availability": availability, "behind": behind, "limits": self._limits(areas, number), "flights": flights,
                "parked": areas.signals.flights.parked(number, run["at"]) if areas.signals.flights.plan(number) else None,
                "affected": {"flights": len(affected), "passengers": sum(item["passengers"] for item in affected), "all": len(effect)},
                "alarms": [item["area"] for item in areas.actions.alarms(number) if item["blocked"] or item["state"] == "alarm"],
                "mode": areas.actions.mode()["mode"]}

    @staticmethod
    def _short(areas, found):
        """Incidents as they are listed, the most urgent first."""
        def line(item):
            about = item["confirmed"] or {"cause": item["cause"], "kind": item["cause_kind"]}
            return {**{name: item[name] for name in ("number", "state", "opened", "priority", "taken_by", "merged_into", "result")},
                    "alerts": item["alerts"] if isinstance(item["alerts"], int) else len(item["alerts"]), "cause": about["cause"],
                    "kind": areas.t(f"cause.{about['kind']}"), "confirmed": bool(item["confirmed"]),
                    "services": [{"service": one["service"], "state": one["state"]} for one in sorted(
                        item.get("services", []), key=lambda one: one["state"] != "failing")]}
        return sorted(map(line, found), key=lambda item: (item["state"] != "open", item["priority"] or "P9", -item["number"]))

    # --- incidents and work

    def _incidents(self, areas, values, person):
        run = self._run(areas, values)
        if run is None:
            return {"run": None}
        return {"run": run, "incidents": self._short(areas, areas.incidents.list(run["number"])),
                "orders": self._orders(areas, areas.actions.work_orders(run["number"])),
                "actions": self._actions(areas, areas.actions.list(run["number"]), person)}

    @staticmethod
    def _orders(areas, found):
        t = areas.t
        failures = {item["failure"]: t.content(item["name"]) for item in areas.incidents.failures()}

        def finding(item):
            return t.content(item["name"]) if item["name"] else t(f"finding.{item['found']}")

        return [{**{name: item[name] for name in ("number", "incident", "resource", "state", "overdue", "due", "note", "closed_by", "closed_at")},
                 "must_find": bool(item["failure"]) and not areas.incidents.finding(item["incident"]),
                 "reason": t(item["reason"][0], **item["reason"][1]), "team": t.content(item["team"]),
                 "steps": [t.content(step) for step in item["steps"] or ()],
                 "failures": [[name, failures.get(name) or t(f"finding.{name}")] for name in areas.incidents.findings(item["resource"])]
                 if item["state"] == "open" and item["incident"] else [],
                 "finding": finding(item["finding"]) if item["finding"] else None} for item in found]

    @staticmethod
    def _actions(areas, found, person):
        t = areas.t
        waiting = {number for run in {item["run"] for item in found} for number in areas.actions.waiting(run)}
        shown = []
        for item in found:
            risk, rehearsal = item["risk"], item["rehearsal"] or {}
            ready = item["state"] == "rehearsed" and item["tier"] == "T1" and not item["approvals_needed"]
            waits = item["number"] in waiting and item["state"] in OPEN and not ready
            against = areas.actions.against(item["number"], person) if waits else None
            shown.append({
                **{name: item[name] for name in ("number", "incident", "state", "tier", "at", "targets", "approvals", "approvals_needed",
                                                 "admins", "blocked")},
                "name": t.content(item["name"]), "state_name": t("action.state_ready" if ready else f"action.state_{item['state']}"),
                "waits": waits, "against": against and t(against[0], **against[1]),
                "steps": [t.content(step) for step in item["steps"]],
                "undo": [t.content(step) for step in item["undo_steps"] or ()] if item["undo"] else [],
                "risk": risk and {"level": risk["level"], "interrupts": risk["factors"]["interrupts"], "text": t(f"risk.{risk['level']}")},
                "rehearsal": {"readings": rehearsal["readings"], "outside": rehearsal["outside"] + rehearsal["missing"]}
                if "readings" in rehearsal else None})
        return shown

    def _incident(self, areas, values, person):
        number = str(values.get("number"))
        if not number.isdecimal():
            raise Refused(problem("refused.unknown_incident", number=number))
        number, t = int(number), areas.t
        found = areas.incidents.show(number)
        run = self._run(areas, {"run": str(found["run"])})
        if found["state"] == "merged":
            return {"run": run, "merged_into": found["merged_into"], "number": number}
        actions, orders = areas.actions.list(incident=number), areas.actions.work_orders(incident=number)
        records = areas.reviews.records(number)
        review = next((item["state"] for item in areas.reviews.list() if item["incident"] == number), None)
        cause = (found["confirmed"] or found)["cause"]
        if found["state"] != "open":  # a service that failed during the incident works again
            found["services"] = [{**item, "state": "failing" if item["minutes"] else "at_risk"} for item in found["services"]]
        states = {item["resource"]: item["state"] for item in found["affected"]} | {item["service"]: item["state"] for item in found["services"]}
        flights = areas.incidents.flights(number)
        affected = [item for item in flights["flights"] if item["effect"] == "affected"]
        change = found["trigger"]["change"]
        ends = {name for name, item in areas.graph.types.resources.items() if item.get("airport_service")}
        return {
            "run": run, **self._short(areas, [found])[0],
            **{name: found[name] for name in ("taken_at", "closed_at", "closed_by")},
            "active": sum(item["ended"] is None for item in found["alerts"]),
            "change": change and {"resource": change["resource"], "at": change["at"], "text": t.content(change["text"])},
            "steps": steps(areas.words, found, actions, orders, review, records),
            "diagram": diagram(areas.signals.paths, {name: item["type"] for name, item in areas.signals.resources.items()}, ends, cause, states),
            "others": {item["resource"]: other["number"] for other in self._open(areas, run["number"]) if other["number"] != number
                       for item in other["affected"] if item["state"] == "abnormal"},
            "states": {name: areas.incidents.state(run["number"], name) for name in areas.signals.known},
            "candidates": [{"resource": item["resource"], "kind": t(f"cause.{item['kind']}"), "score": item["score"],
                            "explained": len(item["explained"])} for item in found["candidates"]],
            "timeline": timeline(areas.words, found, actions, orders, records, review),
            "charts": self._charts(areas, found, change), "actions": self._actions(areas, actions, person), "orders": self._orders(areas, orders),
            "services": [{**{name: item[name] for name in ("service", "state", "minutes")}, "level": item["criticality"]} for item in found["services"]],
            "flights": {"state": flights["state"], "affected": len(affected), "passengers": sum(item["passengers"] for item in affected),
                        "at_risk": len(flights["flights"]) - len(affected)},
            "runbooks": [{"name": name, "title": t.content(item["name"])} for name, item in areas.actions.runbooks.found.items()],
            "similar": [{name: item[name] for name in ("number", "run", "share")} for item in found["similar"]],
            "review": review, "assistant": areas.assistant.state() == "on",
            "uses": self._uses(areas, lambda item: item["task"] in ("explain", "suggest") and str(item["subject"]) == str(number))}

    @staticmethod
    def _uses(areas, wanted=lambda item: True):
        """Answers of the LLM, the newest first."""
        return [{**{name: item[name] for name in ("number", "at", "person", "subject", "judged")}, "answered": item["state"] == "answered",
                 "task": areas.t(f"assistant.task_{item['task']}"), "state": areas.t(f"assistant.use_{item['judged'] or item['state']}")}
                for item in areas.assistant.answers()[::-1] if wanted(item)]

    @staticmethod
    def _charts(areas, incident, change):
        """The readings behind the alerts, with the range that counted then."""
        found, seen = [], set()
        first, now = _seconds(incident["first"]), areas.signals.run(incident["run"])["now"]
        until = min(now, max(_seconds(item["ended"] or item["latest"]) for item in incident["alerts"]) + AROUND)
        for alert in incident["alerts"]:
            key = alert["resource"], alert["metric"]
            metric = areas.signals.known[alert["resource"]].get(alert["metric"])
            if metric is None or key in seen or len(found) == CHARTS:
                continue
            seen.add(key)
            points = _points(areas, incident["run"], *key, first - max(AROUND, 8 * metric.interval), until)
            if len(points) > 1:
                found.append({"resource": key[0], "metric": key[1], "low": alert["low"], "high": alert["high"], "limit": metric.limit,
                              "points": points, "change": change and _seconds(change["at"])})
        return found

    # --- one resource

    def _resource(self, areas, values, person):
        name, run = str(values.get("id")), self._run(areas, values)
        if name not in areas.signals.resources:
            raise Refused(problem("refused.unknown_resource", id=name))
        item, paths, t = areas.graph.show(name), areas.signals.paths, areas.t
        result = {"id": name, "team": t.content(item["team"]) if item.get("team") else None, "status": t(f"status.{item['status']}"),
                  "needs": sorted(paths.direct_causes(name)), "used": sorted(paths.direct(name)), "behind": len(paths.affected(name)),
                  "state": None, "service": None, "charts": [], "incidents": []}
        if run is None:
            return result
        number, now = run["number"], run["at"]
        shown = self._open(areas, number)
        result["state"] = areas.incidents.state(number, name)
        for found in shown:
            services = {one["service"]: one["state"] for one in found["services"]}
            result["service"] = "failing" if result["service"] == "failing" else services.get(name, result["service"])
            if name in services or name in {one["resource"] for one in found["affected"]}:
                result["incidents"].append(found["number"])
        if name in areas.signals.expected(number):
            active = {alert["metric"]: alert for found in shown for alert in found["alerts"] if alert["resource"] == name and not alert["ended"]}
            for metric, about in areas.signals.known[name].items():
                points = _points(areas, number, name, metric, now - max(3600, 60 * about.interval), now)
                if len(points) > 1:
                    alert = active.get(metric, {})
                    result["charts"].append({"resource": name, "metric": metric, "points": points, "low": alert.get("low"),
                                             "high": alert.get("high"), "limit": about.limit, "change": None})
        return result

    # --- maintenance

    def _maintenance(self, areas, values, person):
        run, t = self._run(areas, values), areas.t
        if run is None:
            return {"run": None}
        number = run["number"]
        condition = [{"resource": item["resource"], "value": item["value"],
                      "reason": t(f"condition.{item['reason']}") if item["reason"] else None,
                      "left": areas.words.left(item["resource"], item["left"]) if item["left"] else None,
                      "parts": [{name: part[name] for name in ("metric", "value", "normal", "limit", "share")} for part in item["parts"]]}
                     for item in self._condition(areas, number)]
        return {"run": run, "condition": sorted(condition, key=lambda item: 2 if item["value"] is None else item["value"]), "limits": self._limits(areas, number),
                "cooling": bool(areas.actions.cooling.view(number)),
                "settings": self._actions(areas, [item for item in areas.actions.list(number) if not item["incident"]], person)[::-1],
                "alarms": areas.actions.alarms(number),
                "inspections": [{**item, "name": t.content(item["name"])} for item in areas.actions.inspections(number)],
                "maintenance": areas.incidents.maintenance()[::-1],
                "overlaps": sorted({item for advice in areas.incidents.crowding.list(number) for item in advice["overlaps"]})}

    # --- learning from incidents

    def _reviews(self, areas, values, person):
        t, records = areas.t, {}
        reviews = [{**item, "kind": t(f"cause.{item['kind']}"), "state_name": t(f"review.state_{item['state']}")} for item in areas.reviews.list()]
        for review in reviews:
            for item in areas.reviews.records(review["incident"]):
                records[item["number"]] = {
                    **{name: item[name] for name in ("number", "state", "incidents", "reason", "came_back")}, "kind": t(f"prevention.{item['kind']}"),
                    "text": t.content(item["text"]), "state_name": t(f"review.record_state_{item['state']}"),
                    "ready": item["kind"] != "failure_mode" or bool(item["confirmed"])}
        follow_ups = [{**{name: item[name] for name in ("number", "record", "owner", "due", "state", "overdue", "record_state")},
                       "text": t.content(item["text"])} for item in areas.reviews.follow_ups()]
        return {"reviews": reviews[::-1], "records": [records[number] for number in sorted(records, reverse=True)], "follow_ups": follow_ups[::-1],
                "assistant": areas.assistant.state() == "on", "uses": self._uses(areas),
                "drafts": [{"number": item["number"], "kind": t(f"assistant.draft_{item['kind']}"), "lesson": item["kind"] == "lesson",
                            "report": item["kind"] == "report", "state": item["state"], "state_name": t(f"review.record_state_{item['state']}")}
                           for item in areas.assistant.drafts()[::-1]],
                "figures": [[name, t(f"figures.name_{name}")] for name in FIGURES],
                "runs": [item["run"] for item in areas.simulation.runs()]}

    def _simulation(self, areas, values, person):
        t, titles = areas.t, areas.simulation.scenarios()
        runs = [{**item, "title": t.content(titles.get(item["scenario"], item["scenario"])),
                 "now": times.text(areas.signals.run(item["run"])["now"])} for item in areas.simulation.runs()]
        groups = [[t.content(group["name"]) if group["name"] else t("scenario.other"), [
            [item["name"], t.content(item["title"]) if item["minutes"] is None else
             t("scenario.line", title=t.content(item["title"]), time=simulated_time(t, item["minutes"]))]
            for item in group["scenarios"]]] for group in areas.simulation.scenario_groups()]
        shown = self._run(areas, values)  # for the clock, as on the other pages
        return {"run": shown, "scenarios": groups, "runs": runs[::-1],
                "mode": areas.actions.mode()["mode"], "waiting": self._waiting(areas, shown["number"]) if shown else []}

    def _settings(self, areas, values, person):
        t, messages = areas.t, []
        for item in areas.people.messages(person, unread=False)[::-1][:50]:
            key, found = item["text"]
            words = {name: ", ".join(map(t.content, value)) or "–" if isinstance(value, list) else value for name, value in found.items()}
            messages.append({"at": item["at"], "run": item["run"], "incident": item["incident"], "text": t(key, **words),
                             "unread": item["read"] is None})
        return {"own": areas.people.person(person), "priorities": PRIORITIES, "messages": messages,
                "roles": [[role, t(f"people.role_{role}")] for role in ROLES],
                "people": [{**item, "role_name": t(f"people.role_{item['role']}")} for item in areas.people.list()],
                "assistant": areas.assistant.state()}


def _points(areas, run, resource, metric, since, until):
    """(time, value) of the readings. Of very many, the lowest and the highest of each part are kept."""
    found = [(item.at, round(item.value, 3)) for item in areas.signals.readings(run, resource, metric, since, until)]
    if len(found) <= POINTS:
        return found
    size, kept = 2 * len(found) / POINTS, []
    for place in range(POINTS // 2):
        part = found[round(place * size):round((place + 1) * size)]
        kept += sorted({min(part, key=lambda item: item[1]), max(part, key=lambda item: item[1])})
    return kept


def _seconds(text):
    return int(times.parse(text).timestamp())
