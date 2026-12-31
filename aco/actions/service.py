"""What other areas and the command line may use of the actions.

In each step the simulation calls step() and hands over a site: covers(resource), rehearse(operations, since,
until, points) and carry_out(do, target, text). Without a running scenario nothing can be carried out.
"""
import sqlite3
from pathlib import Path

from ..pkg import times
from ..pkg.errors import Refused, problem
from ..pkg.files import read_numbers
from . import goals, inspections, lines, risk, rules
from .cooling import CoolingAdvice
from .runbooks import Runbooks, described, filled
from .store import Store, dump

SETTINGS = ("settled_s", "check_minutes", "due_hours.P0", "due_hours.P1", "due_hours.P2", "due_hours.P3")
RUNNING = ("proposed", "started", "carried_out", "not_completed", "check_failed", "interrupted")
INSPECT = ("work_order.unknown_cause", "work_order.learned")  # work orders that a check of the cause replaces
UNDECIDED = ("proposed", "rehearsed", "approved_once", "risk_risen", "approved")
OPEN = ("rehearsed", "approved_once", "risk_risen")  # an approval is still missing
NOTED = ("proposed", "advised", "rejected", "approved", "approved_once", "risk_risen", "carried_out", "verified",
         "undone", "undo_failed", "not_recovered", "not_allowed", "rehearsal_failed",
         "withdrawn")  # in the records of the incident
DROPPED = ("outdated", "withdrawn")  # may be proposed again
NO_HELP = (*DROPPED, "rejected", "not_allowed", "rehearsal_failed", "undone", "undo_failed", "not_recovered")  # another one is needed
BASIS = ("runbook", "cause", "kind", "targets", "tier", "steps", "undo_steps")
DAY = 86400
ORDERS = ("order_new", "engineer"), ("order_late", "supervisor"), ("order_duty", "duty-manager")  # who is told of a work order in turn
OF_SETTINGS = ("verified", "undone", "expired")  # states with another meaning for a cooling setting


def state_key(item):
    """The key of the text that names the state of an action."""
    if item["state"] == "rehearsed" and item["tier"] == "T1" and not item["approvals_needed"]:
        return "action.state_ready"
    own = not item["incident"] and item["state"] in OF_SETTINGS
    return f"{'cooling' if own else 'action'}.state_{item['state']}"


class Actions:
    def __init__(self, database, catalogue, graph, signals, incidents, create=False):
        self.graph, self.signals, self.incidents, self.paths = graph, signals, incidents, graph.paths()
        self.people = graph.people
        problems = []
        self.settings = read_numbers(Path(catalogue) / "actions.json", SETTINGS, problems)
        if problems:
            raise Refused(*problems)
        self.runbooks = Runbooks(catalogue, graph.types.resources)
        self.rounds = inspections.read_inspections(catalogue)
        self.store = Store(database, create=create)
        for name, item in self.store.runbooks().items():
            self.runbooks.add(name, item["content"])
        self.cooling = CoolingAdvice(self)
        self.looked = {}  # run -> when the next part of the day ends
        self.told = {}  # work order -> how late it was when people were last told
        self.seen = {}  # incident -> what was known when it was last considered

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.store.close()

    # --- called by the simulation

    def stay_out(self, run):
        """Nothing is proposed or ordered in this run. It shows what happens without ACO."""
        self.store.db.execute("INSERT INTO actions_without VALUES (?)", (run,))

    def ask_causes(self, run):
        """This run also stops when a person has to confirm the cause of an incident."""
        self.store.db.execute("INSERT INTO actions_ask VALUES (?)", (run,))

    def _asks(self, run):
        return self.store.mode()["mode"] == "act" and bool(self.store.rows("SELECT 1 FROM actions_ask WHERE run = ?", run))

    def _ask(self, incident, run, now):
        """Whether the run stops now for the cause of this incident, which happens once: when alerts have settled, and for an
        unknown cause when its window is over, because until then the cause may still be found."""
        number, closed = incident["number"], incident["window_closed"]
        known = incident["analysis"], closed, incident["doubt"]
        if incident["confirmed"] or self.seen.get(("cause", number)) == known \
                or not (closed or now - incident["raised"] >= self.settings["settled_s"]):
            return False
        self.seen["cause", number] = known
        shown = self.incidents.show(number)
        if not self.incidents.needs_person(shown) or shown["result"] == "unknown" and not closed:
            return False
        return bool(self.store.db.execute("INSERT OR IGNORE INTO actions_asked VALUES (?, ?, ?)", (number, run, now)).rowcount)

    def asked(self, run):
        """Numbers of the incidents for which the run stopped and whose cause nobody has confirmed yet."""
        numbers = {row["incident"] for row in self.store.rows("SELECT incident FROM actions_asked WHERE run = ?", run)} \
            - {item["incident"] for item in self.under_check(run)}
        return [item["number"] for item in self.incidents.open(run) if item["number"] in numbers and not item["confirmed"]] \
            if numbers else []

    def paused_for(self, run, now):
        """What the run stopped for at this moment, as (kind, number): the cause of an incident, the result of a check or
        an action. None when somebody stopped it or the program ended."""
        for kind, query in (("cause", "SELECT max(incident) AS number FROM actions_asked WHERE run = ? AND at = ?"),
                            ("check", "SELECT max(work_order) AS number FROM actions_check WHERE run = ? AND told = ? AND due <= told"),
                            ("action", "SELECT max(p.number) AS number FROM actions_proposal p JOIN actions_step s ON s.action = p.number"
                                       " WHERE p.run = ? AND s.at = ? AND s.kind = 'rehearsed'")):
            number = self.store.rows(query, run, now)[0]["number"]
            if number:
                return kind, number
        return None

    # --- checks of a cause on site

    def check_cause(self, number, person, resource=None):
        """Sends staff to check on site whether a resource, by default the calculated cause, is the cause of an incident.
        Returns the number of the work order. The run stops for the result when the time for the check is over."""
        person, shown = self.people.need(person, "work", "check-cause", number, escalated=self.incidents.escalated(number)), self.incidents.show(number)
        run = shown["run"]
        if shown["state"] != "open":
            raise Refused(problem(f"refused.incident_{shown['state']}", number=str(number)))
        if self.signals.run(run)["ended"] is not None:
            raise Refused(problem("refused.run_ended", run=str(run)))
        if self._stays_out(run):
            raise Refused(problem("refused.run_without_actions", run=str(run)))
        if not self.incidents.needs_person(shown):
            raise Refused(problem("refused.cause_known", number=str(number)))
        going = next((item for item in self.under_check(run) if item["incident"] == number), None)
        if going:
            raise Refused(problem("refused.check_open", number=str(number), order=str(going["work_order"])))
        if resource is None:
            found = self.incidents.suggestion(number)
            if found is None:
                raise Refused(problem("refused.no_cause_left", number=str(number)))
            resource = found["cause"]
        elif resource not in self.signals.known:
            raise Refused(problem("refused.unknown_resource", id=resource))
        if not shown["taken_by"]:
            self.incidents.take(number, person)
        return self._send(run, number, resource, person)

    def _send(self, run, incident, resource, person):
        """The open work order for the resource gets the check on top of its work, and one that only asks to look for the
        cause becomes the check, so that there is one for it."""
        now, owner = self._now(run), self.signals.resources[resource]
        due, reason = now + round(self.settings["check_minutes"] * 60), problem("work_order.check_cause", id=resource)
        values = {"reason": dump(reason), "steps": dump([]),
                  "next_check": dump({"check": "inspect", "resource": resource}), "resource": resource,
                  "team": dump(owner["team"] or "–"), "due": due, "changes": None}
        with self.store.change():
            found = [item for item in self.store.work_orders(incident=incident) if item["state"] == "open" and not self.store.checks(order=item["number"])]
            same = next((item for item in found if item["resource"] == resource and item["reason"][0] not in INSPECT), None)
            order = same["number"] if same else next((item["number"] for item in found if item["reason"][0] in INSPECT), None)
            if same:
                self._note_change(same, reason, now)
            elif order:
                names = ", ".join(f"{name} = ?" for name in values)
                self.store.db.execute(f"UPDATE actions_work_order SET {names} WHERE number = ?", (*values.values(), order))
            else:
                order = self.store.add("work_order", run=run, incident=incident, action=None, created=now, **values)
            self.store.add("check", work_order=order, run=run, incident=incident, resource=resource, person=person, at=now, due=due)
        self.told.pop(order, None)  # people hear of the check
        self.incidents.note_check(incident, "check_sent", resource, person)
        return order

    def _note_change(self, order, reason, now):
        self.store.db.execute("UPDATE actions_work_order SET changes = ? WHERE number = ?",
                              (dump([*order["changes"], {"at": now, "reason": reason}]), order["number"]))

    def _with_check(self, order):
        """An open work order as people have to do it now: a check without a result comes first, with its due time, and what
        is urgent stays on top."""
        check = next((item for item in self.store.checks(order=order["number"]) if item["result"] is None), None)
        if order["state"] != "open" or check is None:
            return order
        return {**order, "due": min(order["due"], check["due"]),
                "reason": order["reason"] if order["urgent"] else problem("work_order.check_cause", id=check["resource"])}

    def under_check(self, run):
        """Checks without a result whose incident is open and has no confirmed cause; incident: the one it now belongs to."""
        found = [item for item in self.store.checks(run) if item["result"] is None]
        needed = {item["number"] for item in self.incidents.open(run) if not item["confirmed"]} if found else ()
        found = [{**item, "incident": self.incidents.current(item["incident"])} for item in found]
        return [item for item in found if item["incident"] in needed]

    def _look_for_checks(self, run, now):
        """Whether the run stops now: once for each check, for its result when its time is over, or for the approval of an
        action that waited for a cause that was confirmed while the run went on."""
        wait, open_checks = False, {item["work_order"] for item in self.under_check(run)}
        for check in self.store.checks(run):
            if check["told"] or check["result"] is None and now < check["due"]:
                continue
            self.store.db.execute("UPDATE actions_check SET told = ? WHERE work_order = ?", (now, check["work_order"]))
            if check["result"] is None:
                wait |= check["work_order"] in open_checks
            elif check["cause"] and self.store.mode()["mode"] == "act":
                number = self.incidents.current(check["incident"])
                wait |= any(item["state"] in OPEN and self._needed_now(item, self._risk(item, now)["level"]) > 0
                            for item in self.store.proposals(incident=number))
        return wait

    def last_check(self, run):
        """When the last check of the run was due, in seconds, or None."""
        return max((item["due"] for item in self.store.checks(run)), default=None)

    def _check_result(self, order, check, cause):
        """right, other or unknown, and the cause that follows from what the staff stated."""
        if check is None:
            if cause is not None:
                raise Refused(problem("refused.not_a_check", number=str(order["number"])))
            return None, None
        if not cause:
            raise Refused(problem("refused.no_check_result", number=str(order["number"])))
        if cause == "unknown":
            return "unknown", None
        if cause in ("right", check["resource"]):
            return "right", check["resource"]
        if cause not in self.signals.known:
            raise Refused(problem("refused.unknown_resource", id=cause))
        return "other", cause

    def _checked(self, check, result, cause, person):
        """What the staff found decides about the cause. When it is ruled out, the next calculated one is checked."""
        self.store.db.execute("UPDATE actions_check SET result = ?, cause = ? WHERE work_order = ?",
                              (result, cause, check["work_order"]))
        number = self.incidents.current(check["incident"])
        shown = self.incidents.show(number)
        if shown["state"] != "open":
            return
        if cause:
            self.incidents.confirm_checked(number, cause, person)
        elif not shown["confirmed"]:
            self.incidents.note_check(number, "ruled_out", check["resource"], person)
            found = self.incidents.suggestion(number)
            if found and self.signals.run(check["run"])["ended"] is None:
                self._send(check["run"], number, found["cause"], person)

    def asked_at(self, incident):
        """When the run stopped for the cause of an incident, in seconds, or None."""
        found = self.store.rows("SELECT at FROM actions_asked WHERE incident = ?", incident)
        return found[0]["at"] if found else None

    def _stays_out(self, run):
        return bool(self.store.rows("SELECT 1 FROM actions_without WHERE run = ?", run))

    def step(self, run, now, site):
        """Proposes, carries out and checks. Returns True when people have something new to decide."""
        wait = False
        if self._stays_out(run):
            return False
        self._look_for_alarms(run, now)
        self._look_for_missed(run, now)
        asks = self._asks(run)
        for incident in self.incidents.open(run):
            wait |= self._consider(incident, run, now, site)
            wait |= asks and self._ask(incident, run, now)
        wait |= self._look_for_checks(run, now)
        wait |= self.cooling.look(run, now)
        for proposal in self.store.proposals(run=run):
            state = proposal["state"]
            if proposal["content"].get("setting"):
                wait |= self.cooling.go_on(proposal, now, site)
            elif state == "approved" or state == "rehearsed" and self._runs_itself(proposal, now):
                wait |= self._execute(proposal, now, site)
            elif state == "started":  # the program ended before the result was known
                self.record(proposal, "interrupted", now)
                self._undo(proposal, now, site)
            elif state == "carried_out":
                self._check(proposal, now, site)
        self._tell_of_orders(run, now)
        return wait

    def busy(self, run, now):
        """A cause is being checked on site, an action that followed from such a check waits, or an action still has to be
        checked. A run does not go on only to check a cooling setting."""
        checks = self.store.checks(run)
        if any(item["result"] is None and item["told"] in (0, now) for item in checks):  # now: the run stops for it
            return True
        after = {self.incidents.current(item["incident"]) for item in checks if item["cause"]}
        waiting = (*OPEN, "approved") if self.store.mode()["mode"] == "act" else ()
        if after and any(item["incident"] in after and item["state"] in waiting for item in self.store.proposals(run=run)):
            return True
        return any(item["state"] in ("started", "carried_out") and not item["content"].get("setting") for item in self.store.proposals(run=run))

    def waiting(self, run):
        """Numbers of the actions that people can decide about."""
        acting = self.store.mode()["mode"] == "act"
        return [item["number"] for item in self.store.proposals(run=run) if acting and item["state"] in OPEN]

    def finish(self, run, now, site=None):
        """The run has ended. What is undecided becomes a work order. site is None when the run was broken off."""
        self.store.db.execute("INSERT OR IGNORE INTO actions_finished VALUES (?)", (run,))
        if self._stays_out(run):
            return
        if site:
            for incident in self.incidents.open(run):
                if not self.store.work_orders(incident=incident["number"]):
                    self.seen.pop(incident["number"], None)
                    self._consider(incident, run, now, site, last=True)
        for proposal in self.store.proposals(run=run):
            if proposal["state"] in (*UNDECIDED, "started", "carried_out"):
                self.record(proposal, "expired", now)
                if not proposal["content"].get("setting") and not any(item["action"] == proposal["number"]
                           for item in self.store.work_orders(incident=proposal["incident"])):
                    self.order(proposal, "work_order.undecided", now, steps=True)

    # --- fire alarms

    def _look_for_alarms(self, run, now):
        """A fire alarm stops everything that has not begun in its area."""
        known = self.store.alarms(run)
        for area, state in self.incidents.watched_areas(run).items():
            if state == "alarm" and (area not in known or known[area]["state"] == "over"):
                self.store.add("alarm", run=run, area=area, state="alarm", at=now, recorded=self._recorded())
        areas = self._areas(run)
        if "alarm" not in areas.values():
            return
        for proposal in self.store.proposals(run=run):
            if proposal["state"] in UNDECIDED:
                area, state = self._area(proposal["content"], areas)
                if state == "alarm":
                    self.record(proposal, "withdrawn", now, reason=self.fire_reason("action.fire_alarm", area))

    def _areas(self, run):
        """Area -> alarm or unknown. An alarm lasts until an admin has said that it is over."""
        found = {area: state for area, state in self.incidents.watched_areas(run).items() if state != "normal"}
        return found | {area: "alarm" for area, row in self.store.alarms(run).items() if row["state"] == "alarm"}

    def _area(self, content, areas):
        """(area, state) when ACO would act in an area with a fire alarm or an unknown state."""
        if not content.get("do"):
            return None, None
        line = content.get("line") or {}
        resources = {*content["targets"], *content.get("reaches", ()), *line.get("parts", ()), *line.get("standby_parts", ()), content.get("standby")}
        return next(((area, state) for area, state in sorted(areas.items(), key=lambda item: item[1])  # alarm first
                     if any(self.incidents.inside(resource, area) for resource in resources)), (None, None))

    def fire_reason(self, key, area):
        return problem(key, area=self.signals.resources[area]["name"])

    def alarms(self, run):
        """The state of every area whose fire alarm panel sends data in the run."""
        recorded, found = self.store.alarms(run), []
        for area, state in sorted(self.incidents.watched_areas(run).items()):
            row = recorded.get(area)
            blocked = row is not None and row["state"] == "alarm"
            found.append({"area": area, "state": state, "blocked": blocked, "since": times.text(row["at"]) if blocked else None,
                          "over": {"at": times.text(row["at"]), "person": row["person"], "note": row["note"]}
                          if row and not blocked else None})
        return found

    def alarm_over(self, area, note, person):
        """A supervisor says that an area is safe again."""
        run = self.signals.run()["number"]
        person = self.people.need(person, "decide", "alarm-over", area, escalated=self.incidents.escalated(run=run, area=area))
        note = self._needed(note, "refused.no_note")
        row = self.store.alarms(run).get(area)
        if not row or row["state"] == "over":
            raise Refused(problem("refused.no_alarm", id=area))
        if self.incidents.watched_areas(run).get(area) == "alarm":
            raise Refused(problem("refused.alarm_active", id=area))
        self.store.add("alarm", run=run, area=area, state="over", at=self._now(run), recorded=self._recorded(),
                       person=person, note=note)

    # --- inspections

    def _rounds(self, run, now):
        """(place of the kind, kind of inspection, resource, its state) for everything that sends data in the run."""
        present, started = self.signals.expected(run), self.signals.run(run)["started"]
        return [(place, item, resource, inspections.state(
            item["per_day"], started, now, self.graph.zone,
            [row["at"] for row in self.store.inspections(run, resource)]))
            for place, item in enumerate(self.rounds) for resource in item["resources"] if resource in present]

    def _look_for_missed(self, run, now):
        """One message for each kind of inspection when a part of the day has ended without it."""
        if now < self.looked.get(run, 0):
            return
        missed, ends = {}, [2**62]
        for place, _, resource, found in self._rounds(run, now):
            ends.append(found["until"])
            for _, until in found["missed"]:
                missed.setdefault((place, until), []).append(self.signals.resources[resource]["name"])
        self.looked[run] = min(ends)
        names = self.people.told("site")
        for (place, until), resources in missed.items():
            self.people.send(names, run, f"inspection:{place}:{until}", now,
                             ("message.inspection", {"resources": resources}))

    # --- work orders that wait

    @staticmethod
    def _late(order, now):
        """0 in time, 1 late: the supervisors are told, 2 late by the same time again: the duty managers are told."""
        if order["state"] != "open" or now <= order["due"]:
            return 0
        since = next(item["at"] for item in order["changes"] if item["reason"] == order["reason"])
        return 1 if now <= 2 * order["due"] - since else 2

    def _tell_of_orders(self, run, now):
        """The engineers hear of a new or changed work order, and those after them when it is late. Each person gets each message once."""
        for order in map(self._with_check, self.store.work_orders(run=run)):
            number, late = order["number"], self._late(order, now)
            if order["state"] != "open" or self.told.get(number, -1) >= late:
                continue
            self.told[number], change = late, len(order["changes"]) - 1
            for step, (key, role) in enumerate(ORDERS[:late + 1]):
                key = "order_changed" if change and not step else key
                self.people.send(self.people.holding(role), run, f"order:{number}:{f'{change}:' if change else ''}{step}", now, (
                    f"message.{key}", {"number": str(number), "resource": self.signals.resources[order["resource"]]["name"]}), order["incident"] or None)
            if late > 1 and order["incident"]:
                self.incidents.escalate(order["incident"], number, now)

    def inspections(self, run):
        found = []
        for _, item, resource, state in self._rounds(run, self._now(run)):
            last = next(reversed(self.store.inspections(run, resource)), None)
            found.append({"resource": resource, "name": item["name"], "per_day": item["per_day"], "state": state["state"],
                          "since": times.text(state["since"]), "until": times.text(state["until"]),
                          "missed": [[times.text(at) for at in part] for part in state["missed"]],
                          "last": last and {"at": times.text(last["at"]), "person": last["person"], "note": last["note"]}})
        return found

    def inspected(self, resource, note, person):
        person, run = self.people.need(person, "site", "inspected", resource), self.signals.run()["number"]
        note = self._needed(note, "refused.no_note")
        if all(resource != other for _, _, other, _ in self._rounds(run, self._now(run))):
            raise Refused(problem("refused.no_inspection", id=resource))
        self.store.add("inspection", run=run, resource=resource, at=self._now(run), recorded=self._recorded(),
                       person=person, note=note)

    # --- proposals

    def _consider(self, incident, run, now, site, last=False):
        """last: the cause will not change any more, or the resources have changed."""
        number, areas = incident["number"], self._areas(run)
        known = (incident["analysis"], incident["window_closed"], incident["confirmed"], incident["again"], incident["doubt"],
                 self.store.requested(number), tuple(sorted(areas.items())), incident["checked"])
        for resource, metric in incident["unsafe"]:  # people have to act now, whatever the cause is
            if (number, resource, metric) not in self.seen:
                self.seen[number, resource, metric] = True
                name, values = self._unsafe(resource, self.signals.known[resource][metric])
                self.order({"number": None, "run": run, "incident": number}, name, now, resource=resource,
                            values=values, urgent=True)
        last = last or incident["window_closed"]
        if self.seen.get(number) == known or not (last or now - incident["raised"] >= self.settings["settled_s"]):
            return False
        self.seen[number] = known
        shown = self.incidents.show(number)
        unknown = not shown["confirmed"] and (shown["result"] == "unknown" or shown["cause"] in incident["checked"])
        wish, learned = self.store.requested(number), shown["learned"]
        if learned and learned["alone"] and not shown["confirmed"] and not wish:  # people look before anything is proposed
            content, reason, runbook = None, ("work_order.learned", None), None
        else:
            content, reason, runbook = (None, None, None) if unknown else self._content(shown, now, wish)
        earlier = [proposal for one in (number, *self.incidents.merged(run, number))
                   for proposal in self.store.proposals(incident=one)]
        for proposal in earlier:
            if proposal["state"] in UNDECIDED and (proposal["incident"] != number
                                                   or not self._same(proposal["content"], content)):
                self.record(proposal, "outdated", now)
                proposal["state"] = "outdated"
        if content is None:
            if shown["cause_kind"] == "alarm":
                return False  # its work order already says what to do
            if last or not unknown and rules.certain(shown):
                name, values = reason or ("work_order.unknown_cause" if unknown else "work_order.declining"
                                          if rules.cause(shown)[1] == "declining" else "work_order.no_runbook", None)
                if name in INSPECT and any(self.incidents.current(item["incident"]) == number for item in self.store.checks(run)):
                    return False  # staff look for the cause already, or have done so
                self.order({"number": None, "run": run, "incident": number}, name, now, values=values,
                            resource=rules.cause(shown)[0], check=shown["next_check"],
                            quiet=runbook and runbook.get("quiet_time"),
                            within=DAY if name == "work_order.learned" else None)
            return False
        tried = [item for item in earlier if item["state"] not in DROPPED
                 and self._same(item["content"], content, ("runbook", "targets"))]
        if tried:  # it waits, or it was already tried
            if incident["again"] and tried[-1]["state"] not in UNDECIDED:
                self.order(tried[-1] | {"incident": number}, "work_order.again", now)
            return False
        area, state = self._area(content, areas)
        if state == "alarm":
            name, values = self.fire_reason("work_order.fire_alarm", area)
            self.order({"number": None, "run": run, "incident": number}, name, now, resource=content["targets"][0],
                        values=values, check={"check": "inspect", "resource": content["cause"]})
            return False
        return self._propose(run, number, content, rules.certain(shown), now, site)

    def _unsafe(self, resource, metric):
        """What people have to do at a safety limit: reason and values of the work order."""
        advice = metric.safety_limit.get("advice")
        if advice and metric.shows == "alarm":
            area = self.signals.resources[resource]["location"] or resource
            return "work_order.alarm", {"area": self.signals.resources[area]["name"], "advice": advice}
        if advice:
            return "work_order.report_advice" if metric.shows == "report" else "work_order.unsafe_advice", {
                "resource": self.signals.resources[resource]["name"], "metric": metric.name, "advice": advice}
        return "work_order.unsafe", {"id": resource}

    @staticmethod
    def _same(one, other, names=BASIS):
        return other is not None and all(one[name] == other[name] for name in names)

    def _content(self, shown, now, wish=None):
        """Everything that a proposal shows; the reason when there is no ready standby; and the runbook. Each can be None.

        wish: the runbook that a person asked for.
        """
        resource, kind = rules.cause(shown)
        change = shown["trigger"]["change"]
        if change and change["resource"] not in {resource, *self.paths.causes(resource)}:
            change = None  # it belongs to another cause than the confirmed one
        fitting = resource.split(":")[1], kind, change, self.signals.resources[resource]["criticality"]
        name = wish if self.runbooks.suits(wish, *fitting) else self.runbooks.choose(*fitting)
        if name is None:
            return None, None, None
        runbook, run, line = self.runbooks.found[name], shown["run"], None
        if runbook["targets"] == "trigger":
            targets = [change["resource"]]
        elif runbook["targets"] == "cause":
            targets = [resource]
        elif runbook["targets"] == "whole":
            targets = [whole for whole in [self.graph.whole(resource)] if whole]
            if not targets:
                return None, None, runbook
        else:
            types = runbook["when"].get("types")
            targets = sorted(item["resource"] for item in shown["affected"]
                             if types is None or item["resource"].split(":")[1] in types)
            if not targets:
                return None, None, runbook
        resources, standby = [self.signals.resources[target] for target in targets], None
        if runbook.get("do") == "use_standby":
            standby, reason = lines.ready_standby(self.graph, self.incidents, run, targets[0])
            if len(targets) != 1 or not standby:  # people have to choose or to repair it
                return None, reason if runbook["targets"] == "whole" else None, runbook
            if runbook["targets"] == "whole":
                line = lines.describe(self.graph, self.signals, runbook, targets[0], standby, run, now)
        values = {**{item: (change or {}).get(item, "–") for item in ("setting", "before", "after")},
                  "target": resources[0]["name"], "cause": self.signals.resources[resource]["name"],
                  "standby": self.signals.resources[standby]["name"] if standby else "–"}
        services, others = {}, set()
        for target in line["parts"] if line else targets:
            impact = self.graph.impact(target)
            services |= {item["id"]: item["name"] for item in impact["services"]}
            others |= {item["id"] for item in impact["resources"]}
        return {"runbook": name, "cause": resource, "kind": kind, "change": change and change["number"],
                "score": shown["confidence"], "targets": targets, "tier": rules.tier(runbook, resources),
                **filled(runbook, values, self._abnormal(shown)), "do": runbook.get("do"), "undo": runbook.get("undo"),
                "standby": standby,
                "interrupts": runbook.get("interrupts", False),
                "most_targets": runbook.get("most_targets"), "wait_s": runbook.get("wait_s"),
                "check_s": runbook.get("check_s"), "services": services,
                "affected": sorted(others - {*targets, *(line["parts"] if line else ())}),
                "quiet_time": runbook.get("quiet_time", False), "line": line,
                "goals": line and goals.placed(runbook["goals"], line, self.graph.fed(line["standby_parts"]))
                }, None, runbook

    def _abnormal(self, shown):
        """Type -> names of the abnormal resources."""
        found = {}
        for item in shown["affected"]:
            if item["state"] == "abnormal":
                found.setdefault(item["resource"].split(":")[1], []).append(
                    self.signals.resources[item["resource"]]["name"])
        return found

    def _goals(self, proposal, began, since, until, expected=None):
        """Whether the goals are reached. expected: readings of a rehearsal; otherwise those of the run count."""
        content, run, found = proposal["content"], proposal["run"], {}

        def values(resource, metric, after, end):
            return [item.value for item in self.signals.readings(run, resource, metric, after + 1, end)
                    if item.quality != 2]

        if expected is None:
            found = {point: values(*point, since, until) for point in goals.points(content["goals"])}
        else:
            for resource, metric, _, value in expected:
                found.setdefault((resource, metric), []).append(value)
        parts = content["line"]["parts"]
        before = {(part, goal["metric"]): values(part, goal["metric"], began - goals.BEFORE, began)
                  for goal in content["goals"] for part in parts if "fewer_than_before" in goal}
        return goals.judge(content["goals"], parts, found, before, lambda resource, metric:
                           (until - since) // self.signals.known[resource][metric].interval)

    def _propose(self, run, incident, content, certain, now, site):
        proposal = self.record_proposal(run, incident, content, now)
        content, found = proposal["content"], self._risk(proposal, now)
        self.incidents.note_action(incident, "proposed", proposal["number"], content["name"])
        if content["tier"] == "T3":
            self.record(proposal, "advised", now, found=found)
            self.order(proposal, "work_order.advice", now, steps=True)
            return False
        reason = rules.targets_fit(proposal, self.signals.resources, self.store.blocked(), site.covers)
        if reason:
            self._stop(proposal, reason, now)
            return False
        since = now + content["wait_s"]
        until = since + content["check_s"]
        points = goals.points(content["goals"]) if content["goals"] else self.incidents.points(incident)
        readings = list(site.rehearse([(content["do"], target) for target in content["targets"]], since, until, points))
        result = self._goals(proposal, now, since, until, readings) if content["goals"] else \
            self.incidents.recovery(incident, now, since, until, readings)
        if not result["recovered"]:
            self.record(proposal, "rehearsal_failed", now, result=result)
            self.order(proposal, "work_order.rehearsal_failed", now, steps=content["repair"])
            return False
        self.record(proposal, "rehearsed", now, result=result, found=found)
        if self.store.mode()["mode"] == "advice":
            self.order(proposal, "work_order.advice_only", now, steps=True)
            return False
        return risk.approvals(content["tier"], found["level"]) > 0 or not certain

    def _risk(self, proposal, now):
        """The risk of the action now, and what it means to wait."""
        if proposal["content"].get("setting"):
            return self.cooling.risk(proposal, now)
        content, shown = proposal["content"], self.incidents.show(proposal["incident"])
        services = {service: self.signals.resources[service]["criticality"] for service in content["services"]}
        failing = self.incidents.failing(proposal["run"], services, now)
        targets = [self.signals.resources[target] for target in content["targets"]]

        def at(load):
            return risk.evaluate(content, targets, services, failing, load, shown["confirmed"] is not None)

        found = at(self.signals.flight_load(proposal["run"], now))
        left = [item["remaining"] for item in self.incidents.services(proposal["run"])
                if item["service"] in failing and "remaining" in item]
        later = None if failing else next(
            ((moment, load) for moment, load in self.signals.later_loads(proposal["run"], now)
             if risk.rank(at(load)["level"]) < risk.rank(found["level"])), None)
        area, state = self._area(content, self._areas(proposal["run"]))
        if state == "unknown":  # nobody knows whether the area is safe, so two people decide
            found, later = {**found, "level": "high", "factors": {**found["factors"], "fire_unknown": area}}, None
        return {**found, "waiting": {"failing": sorted(failing), "remaining": min(left, default=None),
                                     "later": later and times.text(later[0]), "load": later and later[1]}}

    def _approved_by(self, proposal):
        """Admins whose approval still counts, and the risk that they or the proposal named."""
        people, found = [], None
        for step in self.store.steps(proposal["number"]):
            if step["kind"] == "risk_risen":
                people = []
            elif step["kind"] in ("approved", "approved_once"):
                people.append(step["person"])
            found = step["risk"] or found
        return people, found

    def _needed_now(self, proposal, level):
        needed = risk.approvals(proposal["content"]["tier"], level)
        return max(1, needed) if self.store.suggested(proposal["incident"], proposal["content"]["runbook"]) else needed

    def _runs_itself(self, proposal, now):
        """A cause that was confirmed or a lower flight load can lower the risk after the proposal."""
        return (proposal["content"]["tier"] == "T1" and self.store.mode()["mode"] == "act"
                and rules.certain(self.incidents.show(proposal["incident"]))
                and self._needed_now(proposal, self._risk(proposal, now)["level"]) == 0)

    # --- execution

    def _refusal(self, proposal, covers):
        """The checks before every approval and execution. State and approval are checked by the callers."""
        if proposal["content"].get("setting"):
            return self.cooling.refusal(proposal)
        if self.store.mode()["mode"] == "advice":
            return problem("refused.advice_only", number=str(proposal["number"]))
        return (rules.incident_fits(proposal, self.incidents.show(proposal["incident"]))
                or rules.targets_fit(proposal, self.signals.resources, self.store.blocked(), covers))

    def _execute(self, proposal, now, site):
        reason = self._refusal(proposal, site.covers)
        if reason:
            self._stop(proposal, reason, now)
            return False
        content = proposal["content"]
        if not self._same(content, self._content(self.incidents.show(proposal["incident"]), now,
                                                 self.store.requested(proposal["incident"]))[0]):
            self.record(proposal, "outdated", now)  # the resources have changed since it was proposed
            self.seen.pop(proposal["incident"], None)
            return any([self._consider(item, proposal["run"], now, site, last=True)
                        for item in self.incidents.open(proposal["run"]) if item["number"] == proposal["incident"]])
        found, (people, before) = self._risk(proposal, now), self._approved_by(proposal)
        needed = self._needed_now(proposal, found["level"])
        if needed and (len(people) < needed or before and risk.rank(found["level"]) > risk.rank(before["level"])):
            self.record(proposal, "risk_risen", now, found=found)
            return True
        try:
            self.record(proposal, "started", now, found=found)
        except sqlite3.IntegrityError:
            return False  # another program was faster
        self.incidents.close_window(proposal["incident"])
        if self._operate(proposal, content["do"], content["steps"][0], site):
            self.record(proposal, "carried_out", now)
            if content.get("line"):
                self.incidents.change_use(proposal["run"], content["line"]["parts"], content["line"]["standby_parts"],
                                          proposal["number"])
        else:
            self.record(proposal, "not_completed", now)
            self._undo(proposal, now, site)
        return False

    @staticmethod
    def _operate(proposal, do, text, site):
        return all([site.carry_out(do, target, text) for target in proposal["content"]["targets"]])

    def _check(self, proposal, now, site):
        content, incident = proposal["content"], self.incidents.current(proposal["incident"])
        began = next(step["at"] for step in self.store.steps(proposal["number"]) if step["kind"] == "carried_out")
        since = began + content["wait_s"]
        until = since + content["check_s"]
        if now < until:
            return
        result = self._goals(proposal, began, since, until) if content.get("goals") else \
            self.incidents.recovery(incident, began, since, until)
        if result["recovered"]:
            self.record(proposal, "verified", now, result=result)
            self.incidents.recovered(incident, {"action": proposal["number"], "name": content["name"]},
                                     (content.get("line") or {}).get("parts", ()))
            if content.get("repair"):  # the action only works around the fault
                self.order(proposal, "work_order.repair", now, steps=content["repair"])
        else:
            self.record(proposal, "check_failed", now, result=result)
            self._undo(proposal, now, site)

    def _undo(self, proposal, now, site):
        content = proposal["content"]
        area, state = self._area(content, self._areas(proposal["run"]))
        if state == "alarm":  # nothing is switched back while people may be near it
            self.record(proposal, "not_recovered", now, reason=self.fire_reason("action.fire_alarm", area))
            self.order(proposal, "work_order.fire_not_undone", now, steps=content["undo_steps"],
                        values=self.fire_reason("action.fire_alarm", area)[1], urgent=True)
            return
        self.incidents.change_back(proposal["run"], proposal["number"])
        if content["undo"] is None:
            self.record(proposal, "not_recovered", now)
            self.order(proposal, "work_order.not_recovered", now)
        elif self._operate(proposal, content["undo"], content["undo_steps"][0], site):
            self.record(proposal, "undone", now)
            self.order(proposal, "work_order.undone", now)
        else:
            self.record(proposal, "undo_failed", now)
            self.incidents.mark_urgent(self.incidents.current(proposal["incident"]))
            for target in content["targets"]:
                self.block(proposal, target)
            self.order(proposal, "work_order.undo_failed", now, urgent=True)

    def _stop(self, proposal, reason, now):
        self.record(proposal, "not_allowed", now, reason=reason)
        self.order(proposal, reason[0], now, steps=True, values=reason[1])

    # --- records

    def record_proposal(self, run, incident, content, now):
        with self.store.change():
            number = self.store.add("proposal", run=run, incident=incident, at=now, content=dump(content))
            self.store.add("step", action=number, kind="proposed", at=now, recorded=self._recorded())
        return self.store.proposal(number)

    def block(self, proposal, target):
        self.store.add("block", resource=target, action=proposal["number"], state="blocked", recorded=self._recorded())

    def fire_area(self, proposal, wanted="alarm"):
        """The area in which the action would work and that has this state, or None."""
        area, state = self._area(proposal["content"], self._areas(proposal["run"]))
        return area if state == wanted else None

    def approved_by(self, proposal):
        return self._approved_by(proposal)[0]

    @staticmethod
    def _recorded():
        return times.stamp(times.utc_now())

    def record(self, proposal, kind, now, person=None, reason=None, result=None, found=None):
        """found: the risk at this time, when it was evaluated."""
        self.store.add("step", action=proposal["number"], kind=kind, at=now, recorded=self._recorded(),
                       person=person, reason=dump(reason), result=dump(result), risk=dump(found))
        if kind in NOTED and proposal["incident"]:
            self.incidents.note_action(proposal["incident"], kind, proposal["number"], proposal["content"]["name"],
                                       person, proposal["content"].get("airport_advice") if kind == "advised" else None)

    def _quiet(self, run, now, resource, minutes):
        """When no flight needs the resource for so many minutes, or else when the flight load is low, within the next
        24 hours. at is None when no such time is known."""
        if minutes is not True:  # as older proposals say it
            found = self.signals.quiet(run, resource, minutes)
            if found["state"] == "found":
                return {"at": found["period"][0], "until": found["period"][1]}
        return {"at": self._low_load(run, now)}

    def _low_load(self, run, now):
        if self.signals.flight_load(run, now) == "low":
            return now
        return next((at for at, load in self.signals.later_loads(run, now) if load == "low" and at <= now + DAY), None)

    def order(self, proposal, reason, now, steps=False, resource=None, check=None, values=None, urgent=False,
               quiet=None, within=None):
        """One open work order for each incident and resource: what is new changes it. Each reason counts once for an incident.
        steps: True for those of the proposal, or others; without any, the next check."""
        why, orders = [reason, values or {}], self.store.work_orders(incident=proposal["incident"])
        content = proposal.get("content")
        if content:  # for another resource, which became the cause, the same reason counts again
            resource = content["cause"] if content.get("line") else content["targets"][0]
            check = {"check": "inspect", "resource": content["cause"]}
            quiet = None if reason == "work_order.repair" else content.get("quiet_time")  # then it stands still already
        if any(one["reason"][0] == reason and (not urgent or one["reason"] == why) and (not content or item["resource"] == resource)
               for item in orders for one in item["changes"]):
            return
        check = None if steps else check or {"check": "inspect", "resource": resource}
        owner = self.signals.resources[resource]
        due = round(self.settings["due_hours.P0" if urgent else f"due_hours.{owner['criticality']}"] * 3600)
        new = {"action": proposal["number"], "reason": why, "steps": content["steps"] if steps is True else steps or [],
               "next_check": check, "resource": resource, "team": owner["team"] or "–", "due": now + min(due, within or due),
               "quiet": self._quiet(proposal["run"], now, resource, quiet) if quiet else None, "urgent": int(urgent)}
        old = self._order_to_change(orders, resource, urgent)
        if old:
            new = self._changed(old, new, now)
            names = ", ".join(f"{name} = ?" for name in new)
            self.store.db.execute(f"UPDATE actions_work_order SET {names} WHERE number = ?", (*self._row(new), old["number"]))
            self.told.pop(old["number"], None)  # people hear of the change
        else:
            self.store.add("work_order", run=proposal["run"], incident=proposal["incident"], created=now, **dict(zip(new, self._row(new))))

    @staticmethod
    def _row(values):
        return [value if name in ("action", "resource", "due", "urgent") else dump(value) for name, value in values.items()]

    def _order_to_change(self, orders, resource, urgent):
        """The open work order for the resource, or one that only asks for the cause, which is now known. Not an urgent one for
        something else that is urgent."""
        found = [item for item in orders if item["state"] == "open" and not (urgent and item["urgent"])]
        return next((item for item in found if item["resource"] == resource), None) \
            or next((item for item in found if not urgent and item["reason"][0] in INSPECT), None)

    @staticmethod
    def _changed(old, new, now):
        """What is urgent stays on top with its due time, and the steps known so far stay below it."""
        changes = [*old["changes"], {"at": now, "reason": new["reason"]}]
        if new["urgent"]:
            due = old["due"] if now < old["due"] < new["due"] else new["due"]
            new = {**new, "action": new["action"] or old["action"], "steps": new["steps"] or old["steps"], "due": due}
        elif old["urgent"]:
            new = {**new, "steps": new["steps"] or old["steps"], **{name: old[name] for name in ("reason", "due", "urgent", "quiet")}}
        if new["steps"]:
            new["next_check"] = None
        return {**new, "changes": changes}

    # --- decisions of people

    @staticmethod
    def _needed(text, missing):
        if not (text or "").strip():
            raise Refused(problem(missing))
        return text.strip()

    def _now(self, run):
        return self.signals.run(run)["now"]

    def _refuse(self, proposal, person, reason):
        """Every refused request is recorded."""
        self.record(proposal, "refused", self._now(proposal["run"]), person, reason)
        raise Refused(reason)

    @staticmethod
    def _by_state(proposal):
        state = "started" if proposal["state"] in RUNNING else proposal["state"]
        return problem(f"refused.action_{state}", number=str(proposal["number"]))

    def approve(self, number, person):
        """Returns how many approvals are still missing."""
        proposal = self.store.proposal(number)
        person = self.people.need(person, "decide", "approve", number, escalated=self.incidents.escalated(proposal["incident"]))
        reason = self._against(proposal, person)
        if reason:
            self._refuse(proposal, person, reason)
        now = self._now(proposal["run"])
        found = self._risk(proposal, now)
        missing = max(0, self._needed_now(proposal, found["level"]) - len(self._approved_by(proposal)[0]) - 1)
        self.record(proposal, "approved_once" if missing else "approved", now, person, found=found)
        return missing

    def against(self, number, person):
        """Why this person could not approve the action now, or None."""
        return self._against(self.store.proposal(number), person)

    def _against(self, proposal, person):
        number, state, by_state = proposal["number"], proposal["state"], self._by_state(proposal)
        if proposal["content"]["tier"] == "T3":
            people_only = [target for target in proposal["content"]["targets"]
                           if self.signals.resources[target]["safety_critical"]]
            reason = problem("refused.only_people", id=people_only[0]) if people_only else \
                problem("refused.action_advised", number=str(number))
        elif any(step["kind"] == "started" for step in self.store.steps(number)):
            reason = by_state  # names the result of the first time
        elif self.store.mode()["mode"] == "advice":
            reason = problem("refused.advice_only", number=str(number))
        elif state not in OPEN:
            reason = by_state
        elif person in self._approved_by(proposal)[0]:
            reason = problem("refused.same_admin", number=str(number), person=person)
        else:  # the site is asked when the action was proposed and before it is carried out
            reason = self._refusal(proposal, lambda resource: True)
        return reason

    def reject(self, number, text, person):
        proposal = self.store.proposal(number)
        person = self.people.need(person, "decide", "reject", number, escalated=self.incidents.escalated(proposal["incident"]))
        text = self._needed(text, "refused.no_reason")
        if proposal["state"] not in (*OPEN, "approved"):
            self._refuse(proposal, person, self._by_state(proposal))
        now = self._now(proposal["run"])
        self.record(proposal, "rejected", now, person, problem("action.reason", text=text))
        if not proposal["content"].get("setting"):  # there everything stays as it is
            self.order(proposal, "work_order.rejected", now, steps=True)

    def helpless(self, incident):
        """Whether no action for this incident helped, waits or goes on."""
        return all(item["state"] in NO_HELP for item in self.store.proposals(incident=incident))

    def mode(self):
        return self.store.mode()

    def set_mode(self, mode, person):
        person = self.people.need(person, "manage", "mode", mode)
        self.store.add("mode", mode=mode, recorded=self._recorded(), person=person)

    def check_runbook(self, content):
        """The parts of a drafted runbook that are wrong. A draft never runs without approval."""
        wrong = self.runbooks.wrong(content)
        return wrong or (["tier"] if content["tier"] == "T1" else [])

    def save_runbook(self, name, content, person):
        """Keeps a runbook that an admin accepted in the database: ACO uses it from the next start of a run, or when one goes on."""
        person = self.people.need(person, "decide", "accept-draft", name)
        wrong = self.check_runbook(content) or (["name"] if name in {**self.runbooks.found, **self.store.runbooks()} else [])
        if wrong:
            raise Refused(problem("refused.bad_draft", items=", ".join(wrong)))
        self.store.add("runbook", name=name, content=dump(content), person=person, recorded=self._recorded())
        self.runbooks.add(name, content)

    def remove_runbook(self, name, person):
        """Takes back a runbook that was accepted here. Those of the catalogue are files."""
        self.people.need(person, "decide", "runbooks", name)
        if name not in self.store.runbooks():
            raise Refused(problem("refused.unknown_runbook" if name not in self.runbooks.found else "refused.runbook_of_catalogue", name=name))
        self.store.db.execute("DELETE FROM actions_runbook WHERE name = ?", (name,))

    def shown_runbooks(self, t):
        """Every runbook with its steps as texts, and who accepted it here, or None for one of the catalogue."""
        own = self.store.runbooks()
        return [{**self.shown_runbook(name, item, t),
                 "accepted": {"person": own[name]["person"], "at": own[name]["recorded"]} if name in own and own[name]["content"] == item else None}
                for name, item in sorted(self.runbooks.found.items(), key=lambda one: (one[1]["tier"], one[0]))]

    @staticmethod
    def shown_runbook(name, item, t):
        """One runbook with its steps as texts, also while it is only a draft."""
        return {"id": name, "name": t.content(item["name"]), "tier": item["tier"], "when": item["when"], **described(item, t),
                "wait_s": item.get("wait_s"), "check_s": item.get("check_s"), "interrupts": bool(item.get("interrupts")), "accepted": None}

    def request(self, incident, runbook, person, suggested=None):
        """Asks for another runbook that fits. It is proposed when the run goes on, and is checked like any other.

        suggested: the targets that the LLM named with it. They have to be those that ACO finds.
        """
        person = self.people.need(person, "work", "request", incident, escalated=self.incidents.escalated(incident))
        shown = self.incidents.show(incident)
        if shown["state"] != "open":
            raise Refused(problem(f"refused.incident_{shown['state']}", number=str(incident)))
        resource = rules.cause(shown)[0]
        if self.signals.resources[resource]["safety_critical"]:
            self.incidents.note_refusal(incident, runbook, person)
            raise Refused(problem("refused.only_people", id=resource))
        if self.store.rows("SELECT 1 FROM actions_finished WHERE run = ?", shown["run"]):
            raise Refused(problem("refused.run_ended", run=str(shown["run"])))
        if self._stays_out(shown["run"]):
            raise Refused(problem("refused.run_without_actions", run=str(shown["run"])))
        content = self._content(shown, self._now(shown["run"]), runbook)[0]
        if content is None or content["runbook"] != runbook:
            raise Refused(problem("refused.runbook_unfit", name=runbook, number=str(incident)))
        if suggested is not None and sorted(suggested) != sorted(content["targets"]):
            raise Refused(problem("refused.other_targets", name=runbook, ids=", ".join(content["targets"])))
        if any(item["state"] not in DROPPED and self._same(item["content"], content, ("runbook", "targets"))
               for item in self.store.proposals(incident=incident)):
            raise Refused(problem("refused.runbook_tried", name=runbook, number=str(incident)))
        self.store.add("request", incident=incident, runbook=runbook, at=self._now(shown["run"]), person=person,
                       suggested=int(suggested is not None))

    def report(self, service, text, person):
        """A problem with an airport service. Returns the incident or the work order that it was added to."""
        person = self.people.need(person, "site", "report", service)
        text, run = self._needed(text, "refused.no_note"), self.signals.run()["number"]
        found = self.signals.resources.get(service)
        if not found or not self.graph.types.resources[found["type"]].get("airport_service"):
            raise Refused(problem("refused.no_service", id=service))
        incident = self.incidents.report(run, service, text, person)
        if incident:
            return {"incident": incident, "work_order": None}
        now = self._now(run)
        order = self.store.add("work_order", run=run, incident=None, action=None, steps=dump([]), created=now,
                               reason=dump(problem("work_order.reported", text=text, person=person)),
                               next_check=dump({"check": "inspect", "resource": service}), resource=service,
                               team=dump("–"), due=now + round(self.settings[f"due_hours.{found['criticality']}"] * 3600))
        return {"incident": None, "work_order": order}

    def clear(self, resource, note, person):
        """A person has looked after a resource whose undo step failed."""
        action = self.store.blocked().get(resource)
        person = self.people.need(person, "decide", "clear", resource,
                                  escalated=bool(action) and self.incidents.escalated(self.store.proposal(action)["incident"]))
        note = self._needed(note, "refused.no_note")
        blocked = self.store.blocked()
        if resource not in blocked:
            raise Refused(problem("refused.not_blocked", id=resource))
        self.store.add("block", resource=resource, action=blocked[resource], state="cleared",
                       recorded=self._recorded(), person=person, note=note)

    def finish_order(self, number, note, person, replaced=None, found=None, cause=None, keep_open=False):
        """replaced: the worn part that was replaced, if there was one. found: the failure that was found on site.
        cause: the result of a check of the cause: right, unknown, or the resource that is the cause instead.
        keep_open: the check is done, other work of the order is not. Without the cause its other work is void, unless it is
        urgent. Returns the state of the order."""
        order = self.work_order(number)
        person = self.people.need(person, "site", "finish", number, escalated=order["escalated"])
        if order["state"] == "closed":
            raise Refused(problem("refused.work_order_closed", number=str(number)))
        note = self._needed(note, "refused.no_note")
        replaced = None if replaced is None else self._needed(replaced, "refused.no_part")
        check, raw = next((item for item in self.store.checks(order=number) if item["result"] is None), None), self.store.work_orders(number=number)[0]
        result, cause = self._check_result(order, check, cause)
        left = check is not None and order["check"]["more"] and (result == "right" or bool(raw["urgent"]))
        if keep_open and not left:
            raise Refused(problem("refused.no_work_left", number=str(number)))
        stays = left and (keep_open or result != "right")
        self._check_finding(order, found, needed=check is None)
        if stays:
            self._note_change(raw, problem("work_order.check_done", person=person, note=note), self._now(order["run"]))
            self.store.db.execute("UPDATE actions_work_order SET replaced = COALESCE(?, replaced) WHERE number = ?", (replaced, number))
        else:
            self.store.db.execute("UPDATE actions_work_order SET state = 'closed', note = ?, closed_by = ?, closed_at = ?,"
                                  " replaced = COALESCE(?, replaced), failure = ? WHERE number = ?",
                                  (note, person, self._now(order["run"]), replaced, dump(order["failure"]), number))
        if found:
            self.incidents.found(order["incident"], order["resource"], found, number, note, person)
        if replaced:
            self.incidents.replaced(order["run"], order["resource"], replaced, number, person)
        if check:
            self._checked(check, result, cause, person)
        return "open" if stays else "closed"

    def _check_finding(self, order, found, needed=True):
        """Whoever closes a work order that names a failure says what was really wrong."""
        if found is None:
            if needed and order["failure"] and not self.incidents.finding(order["incident"]):
                raise Refused(problem("refused.no_finding", names=", ".join(self.incidents.findings(order["resource"]))))
        elif order["incident"] is None:
            raise Refused(problem("refused.finding_without_incident", number=str(order["number"])))
        elif found not in self.incidents.findings(order["resource"]):
            raise Refused(problem("refused.unknown_finding", name=found,
                                  names=", ".join(self.incidents.findings(order["resource"]))))

    # --- reading

    def list(self, run=None, incident=None):
        return [self._shown(item) for item in self.store.proposals(run=run, incident=incident)]

    def show(self, number):
        return self._shown(self.store.proposal(number))

    def _shown(self, proposal):
        steps = self.store.steps(proposal["number"])
        approved, found = self._approved_by(proposal)
        # Risk was not evaluated in older versions, and actions on advice need no approval.
        needed = self._needed_now(proposal, found["level"]) if found else None
        return {**{name: proposal[name] for name in ("number", "run", "state")}, "incident": proposal["incident"] or None,
                "at": times.text(proposal["at"]), **proposal["content"],
                "risk": found, "approvals": approved, "approvals_needed": needed, "approvers": len(self.people.able("decide", self.incidents.escalated(proposal["incident"]))),
                "blocked": sorted(set(self.store.blocked()) & set(proposal["content"]["targets"])),
                "rehearsal": next((step["result"] for step in steps
                                   if step["kind"] in ("rehearsed", "rehearsal_failed")), None),
                "records": [{**{name: step[name] for name in ("number", "kind", "recorded", "person", "reason",
                                                              "result")},
                             "risk": step["risk"] and step["risk"]["level"], "at": times.text(step["at"])}
                            for step in steps]}

    def work_orders(self, run=None, incident=None):
        return [self._order_shown(item) for item in self.store.work_orders(run=run, incident=incident)]

    def work_order(self, number):
        found = self.store.work_orders(number=number)
        if not found:
            raise Refused(problem("refused.unknown_work_order", number=str(number)))
        return self._order_shown(found[0])

    def _worn(self, order):
        """The estimated time until a worn resource reaches its limit, and when to step in, while the work order is open."""
        if order["state"] != "open" or order["resource"] not in self.incidents.wearing \
                or order["resource"] not in self.signals.expected(order["run"]):
            return None, None
        found = self.incidents.condition(order["run"], order["resource"])[0]
        return found["left"], found["advice"]

    def _order_shown(self, order):
        more = order["reason"][0] != "work_order.check_cause"  # it asks for other work than a check, too
        order = self._with_check(order)
        overdue = order["state"] == "open" and order["due"] < self._now(order["run"])
        if order["state"] == "open" and order["incident"]:  # a closed one keeps what it showed
            order = {**order, "failure": self.incidents.suggested(order["incident"], order["resource"])}
        finding = order["incident"] and self.incidents.finding(order["incident"])
        order["finding"] = finding if finding and finding["work_order"] == order["number"] else None
        order["check"] = next(({"resource": item["resource"], "due": times.text(item["due"]), "result": item["result"], "cause": item["cause"], "more": more,
                                "waits": bool(item["told"]) and item["result"] is None}
                               for item in self.store.checks(order=order["number"])), None)
        order["left"], order["advice"] = self._worn(order)
        order["quiet"] = order["quiet"] and {name: times.text(at) for name, at in order["quiet"].items()}
        if order["quiet"] and order["advice"] and order["advice"]["reason"] == "quiet":  # it names the better time
            order["quiet"] = {name: order["advice"][name] for name in ("at", "until")}
        order["escalated"] = self._late(order, self._now(order["run"])) > 1 or self.incidents.escalated(order["incident"])
        return {**order, "overdue": overdue, "urgent": bool(order["urgent"]),
                "changes": [{**item, "at": times.text(item["at"])} for item in order["changes"]], **{name: times.text(order[name])
                                                for name in ("created", "due", "closed_at")}}
