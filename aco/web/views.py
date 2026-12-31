"""The data of every page. Names and sentences are in the language of the reader; what people and systems wrote stays as it is."""
import contextlib
import json
import sqlite3
import threading
import time
from datetime import timedelta

from ..actions.service import OPEN, Actions, state_key
from ..assistant.service import Assistant
from ..collection.service import Collection
from ..graph.service import Graph
from ..incidents.service import Incidents
from ..people.service import ACO, ESCALATED, HOLDER, LISTED, PRIORITIES, RIGHTS, VIEWS, People
from ..pkg import times
from ..pkg.cli import Lines
from ..pkg.errors import Refused, problem
from ..pkg.words import Words, simulated_time
from ..reviews.service import FIGURES, Reviews
from ..signals.service import Signals
from ..simulation.service import Simulation
from .diagram import diagram
from .model import fields, model
from .plans import read_plans
from .timeline import steps, timeline

AHEAD, BEFORE = 90 * 60, 15 * 60  # seconds of flights in the overview
DAY, QUARTER = 24 * 3600, 15 * 60
WALL_CONDITION_S = 300  # the wall finds the condition of machines again after this many seconds: it can take seconds
GOOD = 0.9  # a condition from here on needs no look, as on the engineer page
SPANS = (360, 1440, 4320)  # minutes that the gate chart holds, scrolled; it begins two hours before the time it is moved to
EARLIER_S = 2 * 3600
POINTS = 400  # of a line in a chart
CHARTS = 6  # for one incident
AROUND = 20 * 60  # seconds in a chart before the first alert and after the last


def gates_of_area(areas, area):
    """The gates in an area, such as a pier."""
    return sorted(gate for gate in areas.signals.flights.equipment if areas.signals.resources[gate]["location"] == area)


# What people decide on the model through the pages: the command, what it acts on (a text of the help), and the right that it
# needs. A test compares the rights with those that the areas check.
DECISIONS = (("take", "incident", "work"), ("confirm-cause", "incident", "work"),
             ("check-cause", "incident", "work"), ("close", "incident", "work"),
             ("request", "incident", "work"), ("approve", "action", "decide"), ("reject", "action", "decide"),
             ("clear", "resource", "decide"), ("finish", "work_order", "site"), ("report", "service", "site"),
             ("inspected", "resource", "site"), ("maintenance", "resource", "work"), ("alarm-over", "alarm", "decide"),
             ("accept", "follow_up", "decide"), ("decline", "follow_up", "decide"),
             ("follow-up", "follow_up", "site"), ("mode", "mode", "manage"), ("judge", "answer", "work"),
             ("accept-draft", "draft", "decide"), ("decline-draft", "draft", "decide"), ("run", "run", "run"),
             ("person", "person", "manage"))
OBJECTS = {"alarm": "web.chart_key_alarm", "person": "web.person"}  # otherwise the name of the term in the glossary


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
    def __init__(self, database, catalogue, runs, twins):
        self.place, self.runs, self.twins, self.lock = (database, catalogue), runs, twins, threading.Lock()
        # One connection stays open: it sees every change that others make.
        self.conditions = None, []  # what it was found for, and the result: after some days of readings it takes seconds
        self.wall_conditions = None, 0, []  # for the wall: its run, when, and the result; found again after WALL_CONDITION_S
        self.courses = {}  # the energy of finished runs, which takes a second to find
        self.watch = sqlite3.connect(database, check_same_thread=False, isolation_level=None)
        self.pages = {"names": self._names, "overview": self._overview_page, "sources": self._sources_page, "incident": self._incident,
                      "supervisor": self._supervisor, "engineer": self._engineer,
                      "resource": self._resource, "wall": self._wall,
                      "reviews": self._reviews, "review": self._review, "simulation": self._simulation, "settings": self._settings,
                      "help": self._help, "agent": self._agent}

    def close(self):
        self.watch.close()

    # --- who asks

    @staticmethod
    def texts(t):
        """The texts of the pages, also before a sign-in: without the names of people."""
        return {"texts": {**t.texts("web"), **t.texts("explain")}}

    def people(self, t):
        with People(self.place[0]) as people:
            return {"people": [{**item, "role_name": t(f"people.role_{item['role']}")} for item in people.list()],
                    "rights": RIGHTS, "escalated": ESCALATED, "texts": {**t.texts("web"), **t.texts("explain")}}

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
        # while the run waits: how many actions people can decide about, the causes that they have to confirm, and the checks
        # on site that go on (late: the run waits for the result). The action of a cause under check cannot be approved yet.
        waits = about is not None and about["state"] == "waiting"
        checks = areas.actions.under_check(found["number"]) if waits else []
        under = {item["incident"] for item in checks}
        waiting = [item for item in areas.actions.list(found["number"]) if item["number"] in areas.actions.waiting(found["number"])] if waits else []
        return {"actions": sum(item["incident"] not in under for item in waiting), "escalated": areas.incidents.escalated(run=found["number"]),
                "checks": [{"order": item["work_order"], "resource": item["resource"], "due": times.text(item["due"]), "late": bool(item["told"])}
                           for item in checks],
                "asks": [{"number": number, **Views._suggestion(areas, number)} for number in areas.actions.asked(found["number"])] if waits else [],
                "paused_for": areas.actions.paused_for(found["number"], found["now"]) if waits else None,
                "number": found["number"], "now": times.text(found["now"]), "started": times.text(found["started"]), "at": found["now"],
                "state": about and about["state"], "scenario": about and about["scenario"],
                "title": about and areas.t.content(titles.get(about["scenario"], about["scenario"]))}

    @staticmethod
    def _suggestion(areas, number):
        """The calculated cause of an incident and its reasons as texts."""
        found = areas.incidents.suggestion(number)
        text, *reasons = areas.words.suggestion(found)
        check = next((item for item in areas.actions.under_check(areas.incidents.run_of(number)) if item["incident"] == number), None)
        return {"cause": found and found["cause"], "text": text, "reasons": reasons,
                "check": check and {"order": check["work_order"], "resource": check["resource"], "due": times.text(check["due"])}}

    def _names(self, areas, values, person):
        t, types = areas.t, areas.graph.types.resources
        try:
            plans, refused = read_plans(self.place[1], areas.signals.resources, t), []
        except Refused as refusal:  # the pages work without plans
            plans, refused = [], [t(key, **found) for key, found in refusal.problems]
        return {"offset": areas.graph.zone.utcoffset(None).total_seconds(),
                "resources": {name: [t.content(item["name"]), item["type"], item["criticality"], item["location"],
                                     bool(areas.signals.known[name]),  # whether something can be measured on it
                                     item["system"]]
                              for name, item in areas.signals.resources.items()},
                "types": {name: [t.content(item["name"]), item["domain"], item.get("airport_service", False)] for name, item in types.items()},
                "systems": {name: t.content(title) for name, title in areas.graph.types.systems.items()},
                # relation types: their name from the source, from the target, and which side a failure affects
                "relations": {name: [t.content(item["name"]), t.content(item["reverse"]), item["affected"]]
                              for name, item in areas.graph.types.relations.items()},
                # name, unit, seconds between readings, which side is abnormal, whether wear is watched, whether ACO calculates it
                "metrics": {kind: {name: [t.content(item["name"]), item["unit"], item["interval_s"], item["abnormal"], "wear" in item,
                                          bool(item.get("calculated"))] for name, item in found.items()}
                            for kind, found in areas.signals.metrics.types.items()},
                "plans": plans, "plans_refused": refused,
                "served_by": {name: areas.graph.serving(name) for name, item in areas.signals.resources.items()  # for the business plan
                              if types[item["type"]].get("airport_service")}}

    # --- overview

    @staticmethod
    def _open(areas, run):
        return [areas.incidents.show(item["number"]) for item in areas.incidents.list(run) if item["state"] == "open"]

    @staticmethod
    def _alarms(areas, run, found):
        """The fire alarm state of every watched area, with the open incidents that its alarm panels raised."""
        panels = {}
        for incident in found:
            for alert in incident["alerts"]:
                if alert["kind"] != "missing" and areas.incidents.alarms(alert["resource"]):
                    panels.setdefault(alert["resource"], set()).add(incident["number"])
        return [{**item, "escalated": areas.incidents.escalated(run=run, area=item["area"]), "incidents": sorted({number for panel, numbers in panels.items() if areas.incidents.inside(panel, item["area"]) for number in numbers})}
                for item in areas.actions.alarms(run)]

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
        for item in areas.incidents.supplies.show(run):
            found.append({"resource": item["resource"], "value": item["present"], "limit": 100, "limit_kw": item["limit_kw"],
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
                if item["number"] not in effect or item["effect"] == "affected" and effect[item["number"]]["effect"] != "affected":
                    effect[item["number"]] = {**item, "incident": incident["number"]}
        turns, chart = [], None
        plan = areas.signals.flights.plan(number)
        if plan:
            chart = self._chart(values, run["at"], plan)
            for item in areas.signals.flights.between(number, run["at"] - BEFORE, run["at"] + AHEAD):
                flights.append({**areas.signals.flights.shown(item, run["at"]), "pier": areas.signals.resources[item["gate"]]["location"],
                                "effect": effect.get(item["number"], {}).get("effect"), "incident": effect.get(item["number"], {}).get("incident"),
                                "needs": effect.get(item["number"], {}).get("needs", [])})
            # where aircraft stand: one bar each on the gate chart, from arrival to departure, with the time that each
            # flight works at the gate (deboarding, boarding), as the flights need the gate
            working = {need["flight"]: (need["from_minute"] * 60, need["until_minute"] * 60)
                       for need in areas.signals.flights.needs if need["needs"] == "gate"}
            for item in areas.signals.flights.turns(number, chart["since"], chart["until"]):
                def window(flight, kind):
                    begin, end = (flight["expected"] + round(value) for value in working.get(kind, (0, 0)))
                    if kind == "departure" and item["arrival"]:  # boarding begins when deboarding has ended
                        begin = max(begin, item["arrival"]["expected"] + round(working.get("arrival", (0, 0))[1]))
                    return [times.text(max(begin, item["since"])), times.text(max(min(end, item["until"]), max(begin, item["since"])))]
                turns.append({"gate": item["gate"], "since": times.text(item["since"]), "until": times.text(item["until"]),
                              **{kind: item[kind] and {**areas.signals.flights.shown(item[kind], run["at"]), "works": window(item[kind], kind),
                                                       "effect": effect.get(item[kind]["number"], {}).get("effect")}
                                 for kind in ("arrival", "departure")}})
        affected = [item for item in effect.values() if item["effect"] == "affected"]
        availability = {item["service"]: {key: item[key] for key in ("target", "allowance", "used", "remaining")}
                        for item in areas.incidents.services(number) if item["measured"]}  # this month, of the business view
        incidents = [{**item, **each[item["number"]]} for item in self._short(areas, found)]
        return {"run": run, "incidents": incidents, "waiting": self._waiting(areas, number), "states": states,
                "services": services, "availability": availability, "behind": behind, "limits": self._limits(areas, number), "flights": flights, "turns": turns,
                "chart": chart and {**chart, "since": times.text(chart["since"]), "until": times.text(chart["until"]),
                                    "closed": self._closed(areas, chart, run["at"]), "events": self._events(areas, chart, run),
                                    "traffic": self._traffic(areas, number, chart["since"], -(-(chart["until"] - chart["since"]) // QUARTER))},
                "parked": areas.signals.flights.parked(number, run["at"]) if areas.signals.flights.plan(number) else None,
                "affected": {"flights": len(affected), "passengers": sum(item["passengers"] for item in affected), "all": len(effect)},
                "alarms": [item for item in self._alarms(areas, number, found) if item["blocked"] or item["state"] == "alarm"],
                "cooling": bool(areas.actions.cooling.view(number)), "mode": areas.actions.mode()["mode"]}

    def _overview_page(self, areas, values, person):
        """The overview with what ACO did and whether the data sources of the run answer, which the wall does not show."""
        found = self._overview(areas, values, person)
        if found["run"] is None:
            return found
        read = [item for item in self._sources(areas, found["run"]["number"]) if item["exchange"]]
        controllers = lambda wrong: sorted({item["controller"] for item in read if wrong(item)})
        return {**found, "acted": self._acted(areas, found["run"]["number"]), "asked": self._asked(areas, found["run"]["number"]), "sources": {"read": len(read), "lost": self._lost(areas, read), "silent": controllers(lambda item: item["silent"]),
                                     "alarmed": controllers(lambda item: any(one["alarm"] for one in item["exchange"]["readings"])),
                                     "speaks": self._speaks(areas)}}

    @staticmethod
    def _acted(areas, run):
        """Every action of the run in one line, the latest first: when it last moved, its state and what it brought."""
        saved = {item["number"]: item["result"]["saving"] for item in areas.actions.cooling.results(run)
                 if item["result"] and item["result"].get("clear")}
        found = [{**{name: item[name] for name in ("number", "incident", "state", "approvals")}, "name": areas.t.content(item["name"]),
                  "at": item["records"][-1]["at"] if item["records"] else item["at"], "state_name": areas.t(state_key(item)),
                  "saving": saved.get(item["number"])} for item in areas.actions.list(run)]
        return sorted(found, key=lambda item: (item["at"], item["number"]), reverse=True)

    @staticmethod
    def _asked(areas, run):
        """The incidents of the run about which ACO asked the LLM by itself, the latest first, with what it answered."""
        mine, own = {item["number"] for item in areas.incidents.list(run)}, {}
        for item in areas.assistant.answers():
            if item["person"] == ACO and item["task"] in ("explain", "suggest") and int(item["subject"]) in mine:
                own[int(item["subject"])] = item["number"]
        return [{"incident": number, **Views._llm(areas, number)} for number in sorted(own, key=own.get, reverse=True)]

    @staticmethod
    def _speaks(areas):
        """controller -> the resources whose readings it answers with, by the loaded measuring points, whatever the run reads."""
        found = {}
        for table in areas.collection.tables():
            found.setdefault(table["controller"], set()).update(point["resource"] for point in table["points"])
        return {controller: sorted(resources) for controller, resources in sorted(found.items())}

    @staticmethod
    def _lost(areas, read):
        """The switch that connects ACO, when none of the controllers read in the run answers any more; the same rule as for incidents."""
        return areas.collection.way() if read and all(item["silent"] for item in read) else None

    def _sources_page(self, areas, values, person):
        """All data sources, or one file, or those of a resource, with their last exchange in the run: for the side panel."""
        run, file = self._run(areas, values), values.get("file")
        found = self._sources(areas, run["number"], values.get("id")) if run else []
        return {"at": run and run["at"], "sources": [item for item in found if file in (None, item["file"])], "speaks": self._speaks(areas),
                "lost": self._lost(areas, [item for item in found if item["exchange"]])}

    # --- wall

    def _wall(self, areas, values, person):
        """The overview for the wall of the operations centre, with the last changes of the run."""
        found = self._overview(areas, values, person)
        if found["run"] is not None:
            run, now = found["run"]["number"], found["run"]["at"]
            found["changes"] = self._changes(areas, run)
            found["orders"] = [{name: item[name] for name in ("number", "incident", "resource", "overdue", "due")}
                               for item in areas.actions.work_orders(run) if item["state"] == "open"]
            found["maintenance"] = [{"resources": json.loads(row["resources"]), "until": times.text(row["until"])}
                                    for row in areas.incidents.store.rows(
                                        "SELECT * FROM incidents_maintenance WHERE since <= ? AND until > ? AND ended_by IS NULL"
                                        " ORDER BY until", now, now)]
            found["last"] = next(iter(areas.incidents.store.rows(
                "SELECT number, closed_at FROM incidents_incident WHERE run = ? AND state = 'closed' AND closed_at <= ?"
                " ORDER BY closed_at DESC LIMIT 1", run, now)), None)
            found["last"] = found["last"] and {"number": found["last"]["number"], "closed": times.text(found["last"]["closed_at"])}
            found["coming"] = self._coming(areas, run, now)
            found["traffic"] = self._traffic(areas, run, now)
            # what each incident puts at risk: the equipment behind its cause, so that the wall can say which
            behind, causes = set(found["behind"]), {}
            for own in self._open(areas, run):
                if own["result"] != "unknown" or own["confirmed"]:
                    causes[own["number"]] = (own["confirmed"] or own)["cause"]
            for item in found["incidents"]:
                item["behind"] = sorted(behind & set(areas.signals.paths.affected(causes[item["number"]]))) if item["number"] in causes else []
            # stopped: expected in the run but without a state, as its readings stopped or what carries them is silent
            expected = areas.signals.expected(run)
            found["silent"] = sorted(name for name, state in found["states"].items() if state == "unknown" and name in expected)
        return found

    @staticmethod
    def _traffic(areas, run, since, slots=12):
        """Passengers who depart and arrive in each quarter hour from the one of since, by the expected times of their flights."""
        begin = since // QUARTER * QUARTER
        found = [{"at": times.text(begin + slot * QUARTER), "departures": 0, "arrivals": 0} for slot in range(slots)]
        for item in areas.signals.flights.between(run, begin, begin + slots * QUARTER):
            slot = (item["expected"] - begin) // QUARTER
            if 0 <= slot < slots:
                found[slot]["departures" if item["kind"] == "departure" else "arrivals"] += item["passengers"] or 0
        return found

    def _coming(self, areas, run, now):
        """What the technical team has to do in the next day: maintenance, inspections, and worn machines to look at."""
        found = [{"kind": "maintenance", "at": row["since"], "resources": json.loads(row["resources"])}
                 for row in areas.incidents.store.rows("SELECT * FROM incidents_maintenance WHERE since > ? AND since <= ?"
                                                       " AND ended_by IS NULL", now, now + DAY)]
        for item in areas.actions.inspections(run):
            since, until = (times.parse(item[name]).timestamp() for name in ("since", "until"))
            if item["state"] == "due" or item["state"] == "later" and since <= now + DAY:
                found.append({"kind": "inspection", "at": round(until if item["state"] == "due" else since), "due": item["state"] == "due",
                              "resource": item["resource"], "missed": len(item["missed"])})
        if self.wall_conditions[0] != run or time.monotonic() - self.wall_conditions[1] > WALL_CONDITION_S:
            self.wall_conditions = run, time.monotonic(), self._condition(areas, run)
        found += [{"kind": "wear", "at": None, "resource": item["resource"], "value": item["value"]}
                  for item in self.wall_conditions[2] if item["value"] is not None and (item["value"] < GOOD or item["left"])]
        found.sort(key=lambda item: (item["at"] is None, item["at"] or 0, item.get("value") or 0))
        return [{**item, "at": item["at"] and times.text(item["at"])} for item in found]

    @staticmethod
    def _changes(areas, run, count=10):
        """The newest changes of the run: what people and ACO did about incidents, fire alarms, maintenance and flights."""
        about, t, found = areas.signals.run(run), areas.t, []
        now = about["now"]

        def clock(at):
            return areas.words.screen.time(times.text(at)).strftime("%H:%M")

        def add(at, kind, text, incident=None):
            found.append({"at": at, "kind": kind, "text": text, "incident": incident})

        for row in areas.incidents.store.rows(
                "SELECT event.* FROM incidents_event AS event JOIN incidents_incident AS incident ON incident.number = event.incident"
                " WHERE incident.run = ? AND event.at <= ? ORDER BY event.at DESC, event.number DESC LIMIT ?", run, now, count):
            item = {**json.loads(row["detail"]), **dict(row)}
            add(item["at"], "incident", areas.words.event(item), item["incident"])
        for row in areas.actions.store.rows("SELECT * FROM actions_alarm WHERE run = ? AND at <= ? ORDER BY at DESC LIMIT ?",
                                            run, now, count):
            add(row["at"], "alarm", t(f"web.change_alarm_{row['state']}", area=areas.words.name(row["area"])))
        for row in areas.incidents.store.rows("SELECT * FROM incidents_maintenance WHERE since <= ? AND until >= ?", now, about["started"]):
            names = ", ".join(map(areas.words.name, json.loads(row["resources"])))
            for side, at in (("begins", row["since"]), ("ends", row["until"])):
                if about["started"] <= at <= now:
                    add(at, "maintenance", t(f"web.change_maintenance_{side}", resources=names))
        for row in areas.signals.store.rows(
                "SELECT * FROM signals_flight_change WHERE run = ? AND at <= ? AND field = 'expected' ORDER BY at DESC LIMIT ?",
                run, now, count):
            add(row["at"], "flight", t("web.change_flight", flight=row["number"], before=clock(row["before"]), after=clock(row["after"])))
        found.sort(key=lambda item: -item["at"])
        return [{**item, "at": times.text(item["at"])} for item in found[:count]]

    @staticmethod
    def _short(areas, found):
        """Incidents as they are listed, the most urgent first."""
        def line(item):
            about = item["confirmed"] or {"cause": item["cause"], "kind": item["cause_kind"]}
            return {**{name: item[name] for name in ("number", "state", "opened", "priority", "taken_by", "merged_into", "result", "escalated")},
                    "alerts": item["alerts"] if isinstance(item["alerts"], int) else len(item["alerts"]), "cause": about["cause"],
                    "kind": areas.t(f"cause.{about['kind']}"), "confirmed": bool(item["confirmed"]),
                    "services": [{"service": one["service"], "state": one["state"]} for one in sorted(
                        item.get("services", []), key=lambda one: one["state"] != "failing")]}
        return sorted(map(line, found), key=lambda item: (item["state"] != "open", item["priority"] or "P9", -item["number"]))

    # --- incidents and work

    def _supervisor(self, areas, values, person):
        """What the supervisor of a shift decides and plans: causes, actions, proposals, fire alarm stops and maintenance,
        with the incidents of the run and the open work of the staff."""
        run = self._run(areas, values)
        if run is None:
            return {"run": None}
        incidents = self._short(areas, areas.incidents.list(run["number"]))
        orders = self._orders(areas, areas.actions.work_orders(run["number"]))
        actions = self._actions(areas, areas.actions.list(run["number"]), person)
        found = self._open(areas, run["number"])
        shown = [item for item in found if areas.incidents.needs_person(item)]
        unsure = {item["number"] for item in shown}
        for item in incidents:  # what waits inside an open incident, so that its line says why to open it
            if item["state"] == "open":
                waiting = sum(bool(one["waits"]) and one["incident"] == item["number"] for one in actions)
                open_orders = sum(one["state"] == "open" and one["incident"] == item["number"] for one in orders)
                item["next"] = {"actions": waiting, "orders": open_orders, "confirm": item["number"] in unsure,
                                "close": not waiting and not open_orders and not areas.incidents.why_not_close(item["number"])}
        causes = [{**line, "suggestion": self._suggestion(areas, line["number"]), "llm": self._llm(areas, line["number"])["explain"]} for line in self._short(areas, shown)]
        return {"run": run, "incidents": incidents, "orders": orders, "actions": actions, "causes": causes,
                "alarms": self._alarms(areas, run["number"], found), "maintenance": areas.incidents.maintenance()[::-1],
                "proposals": self._proposals(areas)}

    def _proposals(self, areas):
        """Follow-up work that waits for a supervisor, from the LLM (draft: its number there, or None) and from reviews."""
        t = areas.t
        return [{"draft": number, "incidents": content["incidents"], "kind": t(f"prevention.{content['kind']}"), "came_back": [],
                 "text": t.content(content["text"])} for number, content in self._drafts(areas, "lesson")] + \
            [{**item, "draft": None} for item in self._records(areas) if item["type"] != "failure_mode" and (item["state"] == "proposed" or item["came_back"])]

    @staticmethod
    def _drafts(areas, kind):
        """The undecided drafts of the LLM of one kind, the latest first, each as its number and its content."""
        return [(item["number"], item["content"]) for item in areas.assistant.drafts()[::-1] if item["kind"] == kind and item["state"] == "proposed"]

    @staticmethod
    def _to_check(item):
        """Whether a work order still waits for the result of a check."""
        return item["state"] == "open" and bool(item["check"]) and item["check"]["result"] is None

    @staticmethod
    def _check(areas, item):
        """A check of a cause as its work order shows it. others: what else staff may name as the cause."""
        if not Views._to_check(item):
            return None
        shown = areas.incidents.show(areas.incidents.current(item["incident"]))
        found = {one["resource"] for one in shown.get("candidates", ())} | {one["resource"] for one in shown.get("affected", ())}
        for resource in tuple(found):
            found |= set(areas.signals.paths.causes(resource))
        name = areas.words.name
        return {"waits": item["check"]["waits"], "more": item["check"]["more"], "others": sorted(found - {item["check"]["resource"]}, key=lambda one: (name(one), one))}

    @staticmethod
    def _orders(areas, found):
        t = areas.t
        failures = {item["failure"]: t.content(item["name"]) for item in areas.incidents.failures()}

        def finding(item):
            return t.content(item["name"]) if item["name"] else t(f"finding.{item['found']}")

        def because(reason):
            key, values = reason
            return t(key, **{**values, "id": areas.words.name(values["id"])} if "id" in values else values)

        return [{**{name: item[name] for name in ("number", "incident", "resource", "state", "overdue", "due", "note", "closed_by", "closed_at", "escalated")},
                 "check": Views._check(areas, item),
                 "must_find": bool(item["failure"]) and not Views._to_check(item) and not areas.incidents.finding(item["incident"]),
                 "reason": because(item["reason"]), "team": t.content(item["team"]),
                 "changes": [{"at": one["at"], "text": because(one["reason"])} for one in item["changes"]],
                 "steps": [t.content(step) for step in item["steps"] or ()],
                 "failures": [[name, failures.get(name) or t(f"finding.{name}")] for name in areas.incidents.findings(item["resource"])]
                 if item["state"] == "open" and item["incident"] and not Views._to_check(item) else [],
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
                                                 "approvers", "blocked")},
                "name": t.content(item["name"]), "state_name": t(state_key(item)),
                "waits": waits, "escalated": areas.incidents.escalated(item["incident"]), "against": against and t(against[0], **against[1]),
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
        review = any(item["incident"] == number for item in areas.reviews.list())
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
            # why an action would be refused now, shown before anyone tries it: {action: {texts, resources}}
            "blocked": self._blocked({"close": areas.incidents.why_not_close(int(number)) if found["state"] == "open" else []}, t),
            "change": change and {"resource": change["resource"], "at": change["at"], "text": t.content(change["text"])},
            "steps": steps(areas.words, found, actions, orders, review, records, areas.reviews.waits(number),
                           [item for item in areas.reviews.follow_ups(number) if item["record_state"] != "declined" and item["kind"] != "failure_mode"],
                           found["state"] != "open" or not areas.incidents.why_not_close(number)),
            "diagram": diagram(areas.signals.paths, {name: item["type"] for name, item in areas.signals.resources.items()}, ends, cause, states,
                               {item["service"] for item in found["services"] if item["minutes"] or item["state"] == "failing"}),  # each with its downtime
            "others": {item["resource"]: other["number"] for other in self._open(areas, run["number"]) if other["number"] != number
                       for item in other["affected"] if item["state"] == "abnormal"},
            "states": {name: areas.incidents.state(run["number"], name) for name in areas.signals.known},
            "alarm": found["cause_kind"] == "alarm",  # has no cause to confirm
            "candidates": [{"resource": item["resource"], "kind": t(f"cause.{item['kind']}"), "score": item["score"],
                            "explained": len(item["explained"]), "against": item.get("against")}
                           for item in found["candidates"]],
            "ruled_out": [{"resource": item["resource"], "at": max(reading["at"] for reading in item["readings"]),
                           "readings": [t("incident.ruled_out_reading", metric=areas.words.metric(item["resource"], reading["metric"]),
                                          value=areas.words.amount(item["resource"], reading["metric"], reading["value"]))
                                        for reading in item["readings"]]} for item in found["ruled_out"]],
            "agreement": (found["confirmed"] or {}).get("agreement"), "checked": areas.incidents.checked(number),
            "suggestion": self._suggestion(areas, number) if areas.incidents.needs_person(found) else None,
            "timeline": timeline(areas.words, found, actions, orders, records, review),
            "charts": self._charts(areas, found, change), "actions": self._actions(areas, actions, person), "orders": self._orders(areas, orders),
            "services": [{**{name: item[name] for name in ("service", "state", "minutes")}, "level": item["criticality"]} for item in found["services"]],
            "flights": {"state": flights["state"], "affected": len(affected), "passengers": sum(item["passengers"] for item in affected),
                        "at_risk": len(flights["flights"]) - len(affected)},
            "runbooks": [{"name": name, "title": t.content(item["name"])} for name, item in areas.actions.runbooks.found.items()],
            "similar": [{**{name: item[name] for name in ("number", "run", "share", "origin")},
                         "reference": item["number"] in {case["incident"] for case in found["failure_modes"]}} for item in found["similar"]],
            "review": review, "assistant": areas.assistant.state() == "on",
            "llm": self._llm(areas, number)}

    @staticmethod
    def _llm(areas, number):
        """What the LLM last said about an incident: its cause and its suggestion, each None before anybody asked."""
        t, found = areas.t, {}
        uses = [item for item in areas.assistant.answers() if str(item["subject"]) == str(number)]
        for task in ("explain", "suggest"):
            mine = [item for item in uses if item["task"] == task]
            if not mine:
                found[task] = None
                continue
            use = areas.assistant.answer(max(mine, key=lambda item: (item["state"] == "answered", item["number"]))["number"])
            result = use["result"] or {}
            found[task] = {**{name: use[name] for name in ("number", "at", "model", "judged")}, "own": use["person"] == ACO,
                           "person": use["person"], "answered": use["state"] == "answered" and bool(result),
                           "state": t(f"assistant.use_{use['judged'] or use['state']}")}
            plain = lambda text: areas.assistant.readable(text, use["records"], t)
            says = lambda name: [{"text": plain(item["text"]), "unsupported": bool(item["unsupported"])} for item in result.get(name, ())]
            if found[task]["answered"] and task == "explain":
                known = result["cause"] != "unknown" and not result["dropped"]
                found[task] |= {"cause": result["cause"] if known else None, "kind": t(f"cause.{result['kind']}") if known else None,
                                "first": result["first"], "supports": says("supports"), "against": says("against"),
                                "missing": [plain(text) for text in result["missing"]], "check": plain(result["separating_check"])}
            elif found[task]["answered"]:
                found[task] |= {"runbook": result["name"] and t.content(result["name"]), "draft": result["draft"], "exists": result.get("exists", False), "reasons": says("reasons"),
                                "refused": result["refused"] and t(result["refused"][0], **result["refused"][1])}
        return found

    @staticmethod
    def _uses(areas, wanted=lambda item: True):
        """Answers of the LLM, the newest first."""
        return [{**{name: item[name] for name in ("number", "at", "person", "subject", "judged")}, "answered": item["state"] == "answered",
                 "task": areas.t(f"assistant.task_{item['task']}"), "own": item["person"] == ACO, "state": areas.t(f"assistant.use_{item['judged'] or item['state']}")}
                for item in areas.assistant.answers()[::-1] if wanted(item)]

    @staticmethod
    def _chart(values, at, plan):
        """The time of the gate chart: moved by chart_from seconds from now, chart_span minutes long, within the flight plan."""
        def number(name, default):
            value = str(values.get(name, default))
            return int(value) if value.lstrip("-").isdecimal() else default
        span = number("chart_span", SPANS[0])
        span = span if span in SPANS else SPANS[0]
        since = at - EARLIER_S + number("chart_from", 0)
        since = max(plan["since"], min(since, plan["until"] - span * 60))
        return {"since": since, "until": since + span * 60, "from": since - (at - EARLIER_S), "span": span}

    @staticmethod
    def _events(areas, chart, run):
        """What changes what gates can do, from its start to its end (or now): incidents and maintenance of a gate or what is
        at it, and fire alarms of the area of the gates. kind, gates, since, until, and the number or note."""
        equipment, now, found = areas.signals.flights.equipment, run["at"], []
        gates_of = lambda resources: sorted(gate for gate, there in equipment.items() if there & set(resources))

        def add(kind, gates, begin, end, **about):
            # an end that is not known yet is now; a known one, such as of announced maintenance, may lie ahead
            begin, end = max(begin, chart["since"]), min(end if end is not None else now, chart["until"])
            if gates and begin < end:
                found.append({"kind": kind, "gates": gates, "since": times.text(begin), "until": times.text(end), **about})
        for item in areas.incidents.list(run["number"]):
            if item["state"] == "merged":
                continue
            shown = areas.incidents.show(item["number"])
            closed = shown["closed_at"] and int(times.parse(shown["closed_at"]).timestamp())
            add("incident", gates_of({alert["resource"] for alert in shown["alerts"]}), int(times.parse(shown["first"]).timestamp()),
                closed, number=item["number"], priority=item["priority"])
        for item in areas.incidents.maintenance():
            add("maintenance", gates_of(item["resources"]), int(times.parse(item["since"]).timestamp()),
                int(times.parse(item["until"]).timestamp()), note=item["note"])
        began = {}
        for row in areas.actions.store.rows("SELECT * FROM actions_alarm WHERE run = ? ORDER BY number", run["number"]):
            if row["state"] == "alarm":
                began.setdefault(row["area"], row["at"])
            elif row["area"] in began:
                add("alarm", gates_of_area(areas, row["area"]), began.pop(row["area"]), row["at"])
        for area, at in began.items():
            add("alarm", gates_of_area(areas, area), at, None)
        return found

    @staticmethod
    def _closed(areas, chart, at):
        """The closed hours of the simulated airport within the chart: [since, until] in text."""
        closed = areas.simulation.files.flights.get("closed")
        if not closed:
            return []
        offset = round(areas.graph.zone.utcoffset(None).total_seconds())
        found, day = [], (chart["since"] + offset) // 86400 * 86400 - offset - 86400
        while day < chart["until"]:
            begin = day + closed["from_hour"] * 3600
            end = day + closed["until_hour"] * 3600 + (86400 if closed["until_hour"] <= closed["from_hour"] else 0)
            if end > chart["since"] and begin < chart["until"]:
                found.append([times.text(max(begin, chart["since"])), times.text(min(end, chart["until"]))])
            day += 86400
        return found

    @staticmethod
    def _blocked(found, t):
        return {name: {"texts": [t(key, **values) for key, values in problems],
                       "resources": sorted({one for _, values in problems for one in values.get("resources", ())})}
                for name, problems in found.items() if problems}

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
        item, paths, t, types = areas.graph.show(name), areas.signals.paths, areas.t, areas.graph.types
        # each with what the relation is called from this resource, such as "is powered by"
        named = lambda forward: sorted([there, t.content(types.side(kind, source))]
                                       for there, (kind, source) in paths.direct_named(name, forward).items())
        used, reached = named(True), paths.affected(name)
        # what a failure reaches only through others, with the resources between
        far = sorted([there, [one for _, one in path[:-1]]] for there, path in reached.items() if there not in dict(used))
        linked = [[other, t.content(types.side(kind, source))] for other, kind, source, used in areas.graph.around(name)
                  if used and types.relations[kind]["affected"] == "none"]  # relations along which no failure spreads
        result = {"id": name, "team": t.content(item["team"]) if item.get("team") else None, "status": t(f"status.{item['status']}") if item.get("status") else None,
                  "needs": named(False), "used": used, "far": far, "linked": linked,
                  "fields": fields(t, types.resources[item["type"]], item["fields"]), "safety": item["safety_critical"],
                  "state": None, "service": None, "charts": [], "incidents": [], "condition": False, "sources": []}
        if run is None:
            return result
        number, now = run["number"], run["at"]
        result["sources"] = [{**{key: item[key] for key in ("file", "protocol", "controller", "address", "silent")},
                              "at": item["exchange"]["at"], "readings": item["exchange"]["readings"]}
                             for item in self._sources(areas, number, name) if item["exchange"]
                             and (item["exchange"]["readings"] or name == item["controller"] or name in areas.signals.expected(number))]
        shown = self._open(areas, number)
        result["state"] = areas.incidents.state(number, name)
        for found in shown:
            services = {one["service"]: one["state"] for one in found["services"]}
            result["service"] = "failing" if result["service"] == "failing" else services.get(name, result["service"])
            if name in services or name in {one["resource"] for one in found["affected"]}:
                result["incidents"].append(found["number"])
        if name in areas.incidents.wearing and name in areas.signals.expected(number):
            result["condition"] = areas.incidents.condition(number, name)[0]["value"]  # the rest comes as lines of `condition`
        if name in areas.signals.expected(number):
            active = {alert["metric"]: alert for found in shown for alert in found["alerts"] if alert["resource"] == name and not alert["ended"]}
            for metric, about in areas.signals.known[name].items():
                points = _points(areas, number, name, metric, now - max(3600, 60 * about.interval), now)
                if len(points) > 1:
                    alert = active.get(metric, {})
                    result["charts"].append({"resource": name, "metric": metric, "points": points, "low": alert.get("low"),
                                             "high": alert.get("high"), "limit": about.limit, "change": None})
        return result

    # --- equipment and work on site

    def _engineer(self, areas, values, person):
        """What the staff on site do: work orders, inspections, follow-up work, and the machines that need a look."""
        run, t = self._run(areas, values), areas.t
        if run is None:
            return {"run": None}
        number = run["number"]
        opened = {}  # resource -> its open incidents, by the alerts of the resource in them
        for one in self._open(areas, number):
            for alert in one["alerts"]:
                opened.setdefault(alert["resource"], set()).add(one["number"])
        condition = [{"resource": item["resource"], "value": item["value"], "incidents": sorted(opened.get(item["resource"], ())), "why": item["reason"],
                      "reason": t(f"condition.{item['reason']}") if item["reason"] else None,
                      "left": areas.words.left(item["resource"], item["left"]) if item["left"] else None,
                      "parts": [{name: part[name] for name in ("metric", "value", "normal", "limit", "share")} for part in item["parts"]]}
                     for item in self._condition(areas, number)]
        return {"run": run, "orders": self._orders(areas, areas.actions.work_orders(number)),
                "condition": sorted(condition, key=lambda item: 2 if item["value"] is None else item["value"]),
                "inspections": [{**item, "name": t.content(item["name"])} for item in areas.actions.inspections(number)],
                "follow_ups": self._follow_ups(areas.t, [item for item in areas.reviews.follow_ups() if item["kind"] != "failure_mode"])}

    # --- learning from incidents

    @staticmethod
    def _records(areas):
        """What the reviews proposed, newest first: reference cases, and work for people (type: the kind)."""
        t, records = areas.t, {}
        for review in areas.reviews.list():
            for item in areas.reviews.records(review["incident"]):
                records[item["number"]] = {
                    **{name: item[name] for name in ("number", "state", "incidents", "reason", "came_back")}, "kind": t(f"prevention.{item['kind']}"),
                    "type": item["kind"], "text": t.content(item["text"]), "state_name": t(f"web.case_state_{item['state']}" if item["kind"] == "failure_mode" else f"review.record_state_{item['state']}"),
                    "ready": item["kind"] != "failure_mode" or bool(item["confirmed"])}
        return [records[number] for number in sorted(records, reverse=True)]

    @staticmethod
    def _follow_ups(t, items):
        return [{**{name: item[name] for name in ("number", "record", "owner", "due", "state", "overdue", "record_state")},
                 "text": t.content(item["text"])} for item in items[::-1]]

    def _reviews(self, areas, values, person):
        t = areas.t
        reviews = [{**item, "kind": t(f"cause.{item['kind']}"), "to_decide": areas.reviews.waits(item["incident"])["lessons"],
                    "reference": any(one["kind"] == "failure_mode" and one["state"] == "accepted" for one in areas.reviews.records(item["incident"]))}
                   for item in areas.reviews.list()]
        areas.reviews.courses, run = self.courses, self._run(areas, values)
        summary, brought = areas.reviews.summary(), run and areas.reviews.brought(run["number"])
        # what is missing for a comparison is calculated one after the other, first for the run shown
        facts, known = areas.simulation.facts(), areas.reviews.twins()
        missing = ([run["number"]] if brought and brought["again"] else []) + [item["run"] for item in summary["again"]]
        first = next((number for number in missing if (number, facts[number]["recorded"]) not in known), None)
        if first is not None:
            self.twins.want(facts[first])
        drafts = self._drafts(areas, "runbook")
        drafted = self._runbooks(areas, [areas.actions.shown_runbook(content["name"], content["runbook"], t) for _, content in drafts])
        return {"run": run, "reviews": reviews[::-1],
                "brought": brought,
                "figures": [[name, t(f"figures.name_{name}")] for name in FIGURES],
                "runbooks": self._runbooks(areas),
                "drafted": [{"draft": number, "incident": content["incident"], "runbook": shown} for (number, content), shown in zip(drafts, drafted)],
                "summary": {**summary, "again": len(summary["again"])}}

    @staticmethod
    def _runbooks(areas, found=None):
        """What can be done about which cause: each runbook with its steps. found: only these, such as drafts."""
        t, types = areas.t, areas.graph.types.resources
        return [{**item, "wait": item["wait_s"] and areas.words.duration(item["wait_s"]), "check": item["check_s"] and areas.words.duration(item["check_s"]),
                 "types": [t.content(types[kind]["name"]) + (f" ({', '.join(item['when']['criticality'])})" if "criticality" in item["when"] else "")
                           for kind in item["when"].get("types", ()) if kind in types],
                 "kinds": [t(f"cause.{kind}") for kind in item["when"].get("kinds", ())]} for item in (areas.actions.shown_runbooks(t) if found is None else found)]

    @staticmethod
    def _scoring(areas):
        """The values of the catalogue by which causes are scored and alerts are grouped."""
        settings, duration = areas.incidents.settings, areas.words.duration
        return {"points": {part: settings[f"points.{part}"] for part in ("explains", "abnormal", "first", "logs", "traces")},
                "unknown": settings["confidence.unknown_below"], "confirm": settings["confidence.confirm_below"], "lead": settings["confidence.lead"],
                "lasting": duration(settings["alert.lasting_s"]), "group": duration(settings["incident.group_s"]), "first": duration(settings["incident.first_s"]),
                "before": duration(settings["incident.look_back_s"]), **areas.incidents.EARLIER}

    def _review(self, areas, values, person):
        """One review: what the document says comes as a reading; here its facts, its reference case, its follow-up work and what it waits for."""
        number = str(values.get("number"))
        if not number.isdecimal():
            raise Refused(problem("refused.unknown_incident", number=number))
        number, t = int(number), areas.t
        found = areas.reviews.show(number)  # refused while the incident is not closed
        own = {item["number"]: item for item in areas.reviews.records(number)}
        lessons = [item for item in self._records(areas) if item["number"] in own and item["type"] == "failure_mode"]
        return {"number": number, "cause": found["cause"]["resource"], "kind": t(f"cause.{found['cause']['kind']}"),
                "closed_at": areas.incidents.show(number)["closed_at"],
                "records": lessons,
                "reports": [{"draft": item["number"], "view": item["content"]["view"]} for item in areas.assistant.drafts()[::-1]
                            if item["kind"] == "report" and item["state"] != "declined" and item["content"]["incident"] == number],
                "follow_ups": self._follow_ups(t, [item for item in areas.reviews.follow_ups(number) if item["record_state"] != "declined"]),
                "assistant": areas.assistant.state() == "on"}

    def _help(self, areas, values, person):
        """The model of the airport, for its help topics; the help texts came with the page texts. The clock gets its run."""
        t = areas.t
        decisions = [{"command": command, "text": t(f"help.{command}"), "on": t(OBJECTS.get(on, f"explain.term.{on}.name")),
                      "role": t(f"people.role_{HOLDER[right]}")} for command, on, right in DECISIONS]
        return {"run": self._run(areas, values), "runbooks": len(areas.actions.runbooks.found), "scoring": self._scoring(areas), "decisions": decisions,
                "model": model(areas.graph, areas.actions.runbooks.found.values(), areas.signals.metrics.types, t)}

    @staticmethod
    def _sources(areas, run, resource=None):
        """The measuring-point files with the last exchange of each in the run, without logins. What is wrong is marked: a
        controller that has not answered for three of its intervals (at least a minute), and values with an alarm that has
        not ended. resource: only the files it is read through, with its own readings; of a controller all that it sends."""
        names, exchanges, now = areas.signals.resources, areas.collection.exchanges(run), areas.signals.run(run)["now"]
        name = lambda resource: areas.t.content(names[resource]["name"]) if resource in names else resource
        alarms = {(row["resource"], row["metric"]) for row in areas.incidents.store.rows(
            "SELECT resource, metric FROM incidents_alert WHERE run = ? AND ended IS NULL AND kind != 'missing'", run)}
        found = []
        for table in areas.collection.tables():
            whole = resource in (None, table["controller"])
            if not whole and resource not in {point["resource"] for point in table["points"]}:
                continue
            exchange = exchanges.get(table["file"])
            if exchange:
                exchange = {**exchange, "readings": [{**one, "alarm": (one["resource"], one["metric"]) in alarms
                                                      or (one["resource"], None) in alarms} for one in exchange["readings"] if whole or one["resource"] == resource]}
            wait = max(60, 3 * min((point.get("interval_s", 60) for point in table["points"]), default=60))
            found.append({"file": table["file"], "protocol": table["protocol"], "controller": table["controller"],
                          "name": name(table["controller"]), "address": table["address"],
                          "points": len(table["points"]), "exchange": exchange,
                          "silent": bool(exchange) and now - exchange["at"] > wait})
        return found

    def _simulation(self, areas, values, person):
        t, titles = areas.t, areas.simulation.scenarios()
        runs = [{**item, "title": t.content(titles.get(item["scenario"], item["scenario"])),
                 "now": times.text(areas.signals.run(item["run"])["now"])} for item in areas.simulation.runs()]
        groups = [[t.content(group["name"]) if group["name"] else t("scenario.other"), [
            [item["name"], t.content(item["title"]) if item["minutes"] is None else
             t("scenario.line", title=t.content(item["title"]), time=simulated_time(t, item["minutes"]))]
            for item in group["scenarios"]]] for group in areas.simulation.scenario_groups()]
        shown = self._run(areas, values)  # for the clock, as on the other pages
        ended = {item["scenario"] for item in runs if item["state"] in ("finished", "stopped")}
        stories = {name: {**self._story(t, story), "title": t.content(titles[name]), "ended": name in ended}
                   for name, story in areas.simulation.stories().items()}
        return {"run": shown, "scenarios": groups, "runs": runs[::-1], "stories": stories,
                "mode": areas.actions.mode()["mode"], "waiting": self._waiting(areas, shown["number"]) if shown else []}

    @staticmethod
    def _story(t, story):
        """The explanation of a scenario in the language of the reader, with the simulated times of what happens."""
        start = times.parse(story["start"])
        return {"about": t.content(story["about"]), "answer": t.content(story["answer"]), "start": times.stamp(start),
                "events": [{"at": times.stamp(start + timedelta(minutes=item["at_minute"])), "text": t.content(item["text"])}
                           for item in story["events"]]}

    def _settings(self, areas, values, person):
        t, messages = areas.t, []
        for item in areas.people.messages(person, unread=False)[::-1][:50]:
            key, found = item["text"]
            words = {name: ", ".join(map(t.content, value)) or "–" if isinstance(value, list) else value for name, value in found.items()}
            messages.append({"at": item["at"], "run": item["run"], "incident": item["incident"], "text": t(key, **words),
                             "unread": item["read"] is None})
        return {"own": areas.people.person(person), "priorities": PRIORITIES, "messages": messages,
                "roles": [[role, t(f"people.role_{role}")] for role in LISTED],
                "people": [{**item, "role_name": t(f"people.role_{item['role']}")} for item in sorted(areas.people.list(), key=lambda item: LISTED.index(item["role"]))],
                "assistant": areas.assistant.state(), "by_itself": areas.assistant.settings["by_itself"]}

    def _agent(self, areas, values, person):
        """What the panel of the agent shows beside the conversation: whether an LLM answers, and earlier answers to this person
        and to ACO."""
        return {"assistant": areas.assistant.state(), "model": areas.assistant.settings["model"], "outside": areas.assistant.settings["outside"],
                "uses": self._uses(areas, lambda item: item["task"] != "words" and item["person"] in (person, ACO))[:20]}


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
