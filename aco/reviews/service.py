"""What the command line may use of the reviews."""
import contextlib
import datetime
import json
import statistics

from ..pkg import times
from ..pkg.errors import Refused, problem
from . import building, figures
from .prevention import fitting, read_rules
from .store import Store

FIGURES = figures.FIGURES
STEP = 300  # seconds between two values of a course


def keep_twin(database, run, recorded, found):
    """Stores what the same run without an action showed, or None when it could not be calculated."""
    with contextlib.closing(Store(database)) as store:
        store.keep_twin(run, recorded, found)


class Reviews:
    def __init__(self, database, catalogue, graph, signals, incidents, actions, simulation, create=False):
        self.graph, self.signals, self.incidents, self.people = graph, signals, incidents, graph.people
        self.actions, self.simulation, self.paths = actions, simulation, graph.paths()
        self.rules = read_rules(catalogue, graph.types.resources)
        self.settings = figures.read_settings(catalogue)
        self.courses = {}  # (run, when it was recorded) -> its energy and comfort
        self.store = Store(database, create=create)
        self.update()

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.store.close()

    # --- new reviews

    def update(self):
        """Proposes preventive records for every incident that was closed since the last time."""
        known = {row["incident"] for row in self.store.reviewed()}
        for run in self.simulation.runs():
            for item in self.incidents.list(run["run"]):
                if item["state"] == "closed" and item["number"] not in known:
                    with self.store.change():
                        self._propose(self.incidents.show(item["number"]))

    @staticmethod
    def _sure(incident):
        return incident["confirmed"] is not None or incident["result"] == "likely" or incident["cause_kind"] == "alarm"  # an alarm reports itself

    def _propose(self, incident):
        number = incident["number"]
        self.store.add("reviewed", incident=number, run=incident["run"])
        resource, kind = self._cause(incident)
        change = incident["trigger"]["change"]
        kind_of_resource, setting = resource.split(":")[1], change and change.get("setting")
        values = {"type": self.graph.types.resources[kind_of_resource]["name"], "setting": setting or "–",
                  "target": self.signals.resources[resource]["name"], "run": incident["run"],
                  "scenario": next(run["scenario"] for run in self.simulation.runs() if run["run"] == incident["run"])}
        finding = incident["finding"] and incident["finding"]["found"]
        for name, text in fitting(self.rules, kind_of_resource, kind, change, values, finding):
            same = [item for item in self.store.records() if
                    (item["kind"], item["type"], item["cause"], item["setting"], item["confirmed"])
                    == (name, kind_of_resource, kind, setting, self._sure(incident))]
            in_use = [item["number"] for item in same if item["state"] != "declined"]
            declined = [item["number"] for item in same if item["state"] == "declined"]
            record = in_use[-1] if in_use else self.store.add(
                "record", kind=name, type=kind_of_resource, cause=kind, setting=setting,
                confirmed=int(self._sure(incident)), text=json.dumps(text, ensure_ascii=False),
                declined_before=max(declined, default=None))
            self.store.add("reference", record=record, incident=number)

    @staticmethod
    def _cause(incident):
        confirmed = incident["confirmed"]
        return (confirmed["cause"], confirmed["kind"]) if confirmed else (incident["cause"], incident["cause_kind"])

    # --- reading

    def list(self):
        """The closed incidents, each with its review, the first closed first."""
        found = []
        for row in self.store.reviewed():
            incident = self.incidents.show(row["incident"])
            if incident["state"] != "closed":
                continue
            resource, kind = self._cause(incident)
            found.append({"incident": row["incident"], "run": row["run"], "priority": incident["priority"],
                          "cause": resource, "kind": kind, "closed_at": incident["closed_at"]})
        return found

    def waits(self, incident):
        """How much of what came from a review waits for people: reference cases and proposed work to decide, and follow-up work without an owner."""
        lessons = [item["kind"] == "failure_mode" for item in self.records(incident) if item["state"] == "proposed" or item["came_back"]]
        return {"lessons": sum(lessons), "work": len(lessons) - sum(lessons),
                "no_owner": sum(item["owner"] is None and item["record_state"] != "declined" for item in self.store.follow_ups(incident))}

    def show(self, number):
        if not self.store.reviewed(number) or self.incidents.show(number)["state"] != "closed":
            if self.incidents.show(number)["state"] == "merged":
                raise Refused(problem("refused.incident_merged", number=str(number)))
            raise Refused(problem("refused.not_closed", number=str(number)))
        incident = self.incidents.show(number)
        actions = self.actions.list(incident=number)
        resource, kind = self._cause(incident)
        involved = {resource, *(alert["resource"] for alert in incident["alerts"])}
        started = self.simulation.fault_start(incident["run"], building.seconds(incident["first"]), involved)
        types = self.graph.types.resources
        return {
            "incident": number, "run": incident["run"],
            "cause": {"resource": resource, "kind": kind, "score": incident["confidence"],
                      "confirmed_by": incident["confirmed"] and incident["confirmed"]["by"],
                      "sure": self._sure(incident)},
            "finding": incident["finding"],
            "trigger": incident["trigger"], "response": building.response(incident, actions, started),
            "timeline": building.timeline(incident, actions, self.actions.work_orders(incident=number)),
            "impact": building.impact(incident, self.paths, self.signals.resources,
                                      lambda other: types[other.split(":")[1]].get("airport_service", False)),
            "records": self.records(number), "follow_ups": self.follow_ups(number)}

    def follow_ups(self, incident=None):
        today, again = datetime.date.today().isoformat(), self._came_back()
        return [{**item, "came_back": again.get(item["record"], []),
                 "overdue": item["state"] == "open" and item["record_state"] != "declined" and item["due"] is not None
                 and item["due"] < today}
                for item in self.store.follow_ups(incident)]

    def records(self, incident):
        again = self._came_back()
        return [{**item, "came_back": again.get(item["number"], [])} for item in self.store.records(incident)]

    # --- figures over several runs

    def _repeats(self):
        """Incidents with the confirmed cause and the failure of an earlier one: incident -> what is known about it.

        The second result has the incidents with a confirmed cause. Runs that were made for a comparison do not count.
        """
        found, confirmed, earlier, runs = {}, set(), {}, self.simulation.facts()
        for run, item in sorted(runs.items()):
            for incident in [] if item["special"] else self.incidents.list(run):
                if incident["state"] == "merged" or not incident["confirmed"]:
                    continue
                number, finding = incident["number"], self.incidents.finding(incident["number"])
                confirmed.add(number)
                key = incident["confirmed"]["cause"], incident["confirmed"]["kind"], finding and finding["found"]
                before = earlier.setdefault(key, [])
                if before:
                    records = {record["number"]: record for other in before for record in self.store.records(other)
                               if record["state"] == "accepted" and record["kind"] != "failure_mode"}
                    found[number] = {"incident": number, "run": run, "earlier": before[-1], "records": sorted(
                        name for name, record in records.items() if item["recorded"] and record["decided"] <= item["recorded"])}
                before.append(number)
        return found, confirmed

    def _came_back(self):
        """Preventive record -> the repeats that it did not prevent and that no admin has looked at."""
        found = {}
        if any(item["state"] == "accepted" for item in self.store.records()):
            kept = {item["number"]: item["kept"] or 0 for item in self.store.records()}
            for number, item in self._repeats()[0].items():
                for record in item["records"]:
                    if number > kept[record]:
                        found.setdefault(record, []).append(number)
        return found

    def _facts(self, run):
        """What the figures need from every incident of a run."""
        known = self.simulation.facts()[run]
        listed = [item for item in self.incidents.list(run) if item["state"] != "merged"]
        named = next((item["number"] for item in listed if item["cause"] == known["cause"]), listed[0]["number"] if listed else None)
        found = []
        for item in listed:
            shown, actions = self.incidents.show(item["number"]), self.actions.list(incident=item["number"])
            involved = {shown["cause"], *(alert["resource"] for alert in shown["alerts"])}
            started = self.simulation.fault_start(run, building.seconds(shown["first"]), involved)
            right = figures.right(shown, known["cause"]) if known["cause"] and item["number"] == named else None
            found.append(figures.fact(shown, building.response(shown, actions, started), actions, right, known["end"],
                                      self.settings["approval_minutes"] * 60, self.actions.asked_at(item["number"])))
        return found, named

    def figures(self, period=None):
        """The figures of a period such as 1-5, or of all runs, and whether the goals are met."""
        runs, facts = self.simulation.facts(), {}
        first, last = figures.parse(period) if period else (1, max(runs, default=0))
        chosen = [item for run, item in sorted(runs.items()) if first <= run <= last]
        counted = [item["run"] for item in chosen if not item["special"] and item["state"] == "finished"]
        mine = [item for run in counted for item in self._facts(run)[0]]

        def without(fact):
            return self._same_without(fact, runs, facts)

        repeats, confirmed = self._repeats()
        numbers = {item["incident"] for item in mine}
        found = figures.calculate(mine, [item for number, item in repeats.items() if number in numbers], len(confirmed & numbers),
                                  self.settings)
        goals = figures.goals(found, mine, without, self.settings)
        goals["recover"]["missing"] = [{name: runs[run][name] for name in ("run", "scenario", "seed")}
                                       for run in goals["recover"]["missing"]]
        return {"simulated": True, "first": first, "last": last, "runs": counted, "incidents": len(mine),
                "left_out": {"comparison": sum(item["special"] for item in chosen),
                             "unfinished": sum(not item["special"] and item["state"] != "finished" for item in chosen)},
                "figures": found, "goals": goals}

    def _idle(self, item):
        """Whether a finished run shows how long a fault lasts when no action is carried out: ACO only advised, or was not asked."""
        settings = item["settings"]
        return item["state"] == "finished" and settings is not None and settings["limits"] == "usual" and (
            not settings["actions"] or settings["mode"] == "advice" and not self._carried(item["run"]))

    def _carried(self, run):
        return any(step["kind"] == "carried_out" for action in self.actions.list(run) for step in action["records"])

    def _runs_without(self, run, runs):
        """The runs of the same scenario and seed in which no action was carried out."""
        return [item["run"] for item in runs.values() if item["run"] != run["run"]
                and all(item[name] == run[name] for name in ("scenario", "seed", "content")) and self._idle(item)]

    def _same_without(self, fact, runs, facts):
        """The incident with the same cause in the latest run of the same scenario and seed in which no action was carried out, or
        None. facts: those of the runs that are known already; it grows."""
        run = runs[fact["run"]]
        same = self._runs_without(run, runs)
        if not same:
            twin = self._twin(run)
            return next((item for item in twin["facts"] if item["cause"] == fact["cause"]), None) if twin else None
        if same[-1] not in facts:
            facts[same[-1]] = self._facts(same[-1])[0]
        return next((item for item in facts[same[-1]] if item["cause"] == fact["cause"]), None)

    def measured(self, run):
        """What a comparison needs from a run without an action, to be stored for its counterpart."""
        item = self.simulation.facts()[run]
        return {"facts": self._facts(run)[0], "orders": len(self.actions.work_orders(run=run)), "course": [[at, *values] for at, values in self._course(item).items()]}

    def twins(self):
        return self.store.twins()

    def _twin(self, item):
        """What the same run without an action showed, which ACO calculated itself. None: not calculated, or not possible."""
        return self.store.twins().get((item["run"], item["recorded"]))

    def summary(self):
        """What all finished runs show about ACO, apart for those in which it acted and those in which it only advised.

        saved: the times of the same faults with and without a carried out action. again: the scenarios to run in the
        other mode, so that there is something to compare."""
        runs, facts = self.simulation.facts(), {}
        counted = self._modes(runs)
        sides = {mode: self._side(chosen, facts) for mode, chosen in counted.items()}
        found = self._brought(runs, counted["act"], facts)
        known = self.store.twins()
        return {"sides": sides, **found, "failed": sum((item["run"], runs[item["run"]]["recorded"]) in known for item in found["again"]), "warned": self._warned(sorted(counted["act"] + counted["advice"]))}

    def brought(self, run):
        """The same for one run, or None while it goes on. with_run: the run of the same scenario and seed in the other mode
        that it is compared with, or None. other: its figures; calculated: whether ACO calculated it itself. again: whether there is nothing to
        compare with; failed: and ACO could not calculate it."""
        runs, facts = self.simulation.facts(), {}
        item = runs.get(run)
        if item is None or item["state"] != "finished":
            return None
        mode = "act" if self._carried(run) or item["settings"] and item["settings"]["mode"] == "act" else "advice"
        if mode == "act":
            acted, others = [run], self._runs_without(item, runs)
        else:  # it can be what a run with an action is compared with
            others = [other for other in self._modes(runs)["act"] if self._idle(item) and self._carried(other)
                      and all(runs[other][name] == item[name] for name in ("scenario", "seed", "content"))]
            acted = others[-1:]
        found = self._brought(runs, acted, facts, None if mode == "act" else run)
        compared = found["saved"]["from"] or found["energy"]["from"]
        other = None
        if compared:
            twin = None if others else self._twin(item)
            other = self._figures_of(twin["facts"], 1, twin["orders"]) if twin else self._side([others[-1]], facts)
        return {"mode": mode, "side": self._side([run], facts), "other": other, "warned": self._warned([run]), "scenario": item["scenario"], "seed": item["seed"],
                **found, "again": bool(found["again"]), "with_run": others[-1] if compared and others else None, "calculated": bool(compared and not others),
                "failed": bool(found["again"]) and (run, item["recorded"]) in self.store.twins()}

    def _modes(self, runs):
        """The finished runs, apart from special ones, in which ACO acted and in which it only advised."""
        counted = {"act": [], "advice": []}
        for run, item in sorted(runs.items()):
            if item["state"] == "finished" and not item["special"] and item["settings"]:
                counted["act" if item["settings"]["mode"] == "act" or self._carried(run) else "advice"].append(run)
        return counted

    def _side(self, chosen, facts):
        """The figures of these runs. facts: those that are known already; it grows."""
        for run in chosen:
            facts.setdefault(run, None)
            facts[run] = facts[run] or self._facts(run)[0]
        return self._figures_of([fact for run in chosen for fact in facts[run]], len(chosen),
                                sum(len(self.actions.work_orders(run=run)) for run in chosen))

    def _figures_of(self, mine, runs, orders):
        found = figures.calculate(mine, [], 0, self.settings)
        return {"runs": runs, "incidents": len(mine), "orders": orders,
                **{name: {key: found[name][key] for key in ("value", "from")} for name in ("detect", "cause", "recover", "actions")}}

    def _brought(self, runs, acted, facts, idle=None):
        """The time and energy saved in these runs against the same ones without an action. idle: only against this run."""
        self._side(acted, facts)
        if idle is not None:
            runs = {run: runs[run] for run in (*acted, idle)}
        goal = figures.goals(figures.calculate([], [], 0, self.settings), [fact for run in acted for fact in facts[run]],
                             lambda fact: self._same_without(fact, runs, facts), self.settings)["recover"]
        again = {(runs[run]["scenario"], runs[run]["seed"]): run for run in goal["missing"]}
        energy, alone = self._energy(runs, acted)
        again |= {(runs[run]["scenario"], runs[run]["seed"]): run for run in alone}
        again = {key: run for key, run in again.items() if not self._twin(runs[run])}
        return {"saved": {name: goal[name] for name in ("with_s", "without_s", "from")}, "energy": energy,
                "again": [{"run": run, "scenario": scenario, "seed": seed} for (scenario, seed), run in again.items()][::-1]}

    def _energy(self, runs, acted):
        """The measured energy of cooling in the runs in which its setting was changed, and in the same runs without an action;
        and the runs that have no such counterpart. The comfort is the share of the readings of areas with people."""
        pairs, alone = {}, []
        for run in acted:
            if any(item["to"] != item["from"] for item in self.actions.cooling.results(run)):
                same, twin = self._runs_without(runs[run], runs), self._twin(runs[run])
                if same or twin:
                    other = self._course(runs[same[-1]]) if same else {at: values for at, *values in twin["course"]}
                    pairs[runs[run]["scenario"], runs[run]["seed"]] = self._course(runs[run]), other  # a repeated run counts once
                else:
                    alone.append(run)
        sums, count = [[0, 0, 0], [0, 0, 0]], 0
        for courses in pairs.values():
            both = courses[0].keys() & courses[1].keys()
            count += bool(both)
            for found, course in zip(sums, courses):
                for at in both:
                    for place, value in enumerate(course[at]):
                        found[place] += value
        kwh = [round(kw * STEP / 3600) for kw, _, _ in sums]
        comfort = [round(kept / used, 3) if used else None for _, used, kept in sums]
        return {"with_kwh": kwh[0] if count else None, "without_kwh": kwh[1] if count else None,
                "with_comfort": comfort[0], "without_comfort": comfort[1], "from": count}, alone

    def _course(self, item):
        """A finished run does not change any more. After a reset another run can have its number."""
        run, key = item["run"], (item["run"], item["recorded"])
        if key not in self.courses:
            self.courses[key] = self.signals.cooling.course(run, self.signals.run(run)["started"])
        return self.courses[key]

    def _warned(self, chosen):
        """How long before a safety limit was passed ACO had opened the incident. An alarm has no limit to warn of.

        from: the incidents beyond a safety limit; before: those of them that were opened earlier; ahead_s: their average."""
        ahead = []
        for run in chosen:
            for item in self.incidents.list(run):
                if item["state"] == "merged":
                    continue
                shown = self.incidents.show(item["number"])
                passed = [building.seconds(alert["started"]) for alert in shown["alerts"] if alert["kind"] == "unsafe"
                          and self.signals.known[alert["resource"]][alert["metric"]].shows != "alarm"]
                if passed:
                    ahead.append(min(passed) - building.seconds(shown["opened"]))
        early = [value for value in ahead if value > 0]
        return {"ahead_s": round(statistics.fmean(early)) if early else None, "before": len(early), "from": len(ahead)}

    def compare(self, one, other):
        runs = self.simulation.facts()
        for run in (one, other):
            if run not in runs:
                raise Refused(problem("refused.unknown_run", run=str(run)))
        differences, sides = figures.differences(runs[one], runs[other]), []
        for run in (one, other):
            facts, named = self._facts(run)
            first = next((item for item in facts if item["incident"] == named), None)
            # A false incident has no fault, so the times come from one that has.
            timed = first if first and first["known"] else next((item for item in facts if item["known"]), None)
            sides.append({"run": run, "incidents": len(facts), "alerts": self.incidents.noise(run)["combined"], "right": runs[run]["right"],
                          **{name: timed and timed[name] for name in ("detect_s", "recover_s")},
                          **{name: first and first[name] for name in ("cause", "confidence", "result")}})
        return {"simulated": True, "scenario": runs[one]["scenario"], "seed": runs[one]["seed"], "differences": differences, "sides": sides}

    # --- decisions of people

    @staticmethod
    def _needed(text, missing):
        if not (text or "").strip():
            raise Refused(problem(missing))
        return text.strip()

    @staticmethod
    def _date(text):
        try:
            return None if text is None else datetime.date.fromisoformat(text).isoformat()
        except ValueError:
            raise Refused(problem("refused.bad_date", value=text)) from None

    def _undecided(self, number):
        record = self.store.record(number)
        if record["state"] != "proposed" and not self._came_back().get(number):
            raise Refused(problem(f"refused.record_{record['state']}", number=str(number)))
        return record

    def accept(self, number, person, owner=None, due=None):
        """Puts a record into effect and returns the number of its follow-up work. A reference case has none, unless an owner
        or a due date is named."""
        person, due = self.people.need(person, "decide", "accept", number), self._date(due)
        owner = None if owner is None else self._needed(owner, "refused.no_name")
        record = self._undecided(number)
        if record["state"] == "accepted":  # the fault came back, and the record stays in effect
            follow_up, = [item["number"] for item in self.store.follow_ups() if item["record"] == number]
            self.store.update("record", number, kept=max(self._came_back()[number]))
            if owner or due:
                self.store.update("follow_up", follow_up, **{name: value for name, value in (("owner", owner), ("due", due)) if value},
                                  person=person, changed=times.stamp(times.utc_now()))
            return follow_up
        if record["kind"] == "failure_mode" and not record["confirmed"]:
            raise Refused(problem("refused.record_unconfirmed", number=str(number)))
        now = times.stamp(times.utc_now())
        with self.store.change():
            self.store.update("record", number, state="accepted", person=person, decided=now)
            follow_up = None if record["kind"] == "failure_mode" and not (owner or due) else self.store.add(
                "follow_up", record=number, incident=record["incidents"][0], owner=owner, due=due, person=person, changed=now)
        if record["kind"] == "failure_mode":
            self.incidents.learn(record["incidents"][0], record["text"])
        return follow_up

    def add_lesson(self, kind, incidents, text, person, owner=None, due=None):
        """Puts a lesson into effect that the LLM drafted from several closed incidents. Returns its follow-up work."""
        person, due = self.people.need(person, "decide", "accept-draft"), self._date(due)
        owner, now = None if owner is None else self._needed(owner, "refused.no_name"), times.stamp(times.utc_now())
        resource, _ = self._cause(self.incidents.show(incidents[0]))
        with self.store.change():
            # The cause "lesson" keeps it apart from the records that the rules propose for a single incident.
            record = self.store.add("record", kind=kind, type=resource.split(":")[1], cause="lesson", confirmed=1,
                                    text=json.dumps(text, ensure_ascii=False), state="accepted", person=person, decided=now)
            for incident in incidents:
                self.store.add("reference", record=record, incident=incident)
            return self.store.add("follow_up", record=record, incident=incidents[0], owner=owner, due=due, person=person,
                                  changed=now)

    def decline(self, number, reason, person):
        person, reason = self.people.need(person, "decide", "decline", number), self._needed(reason, "refused.no_reason")
        with self.store.change():
            self._undecided(number)
            self.store.update("record", number, state="declined", person=person, reason=reason,
                              decided=times.stamp(times.utc_now()))

    def change_follow_up(self, number, person, owner=None, due=None, done=False):
        person, due = self.people.need(person, "site", "follow-up", number), self._date(due)
        with self.store.change():
            found = self.store.follow_ups(number=number)
            if not found:
                raise Refused(problem("refused.unknown_follow_up", number=str(number)))
            if found[0]["state"] == "done":
                raise Refused(problem("refused.follow_up_done", number=str(number)))
            values = {"owner": owner and owner.strip(), "due": due, "state": "done" if done else None}
            values = {name: value for name, value in values.items() if value}
            if not values:
                raise Refused(problem("refused.nothing_to_change"))
            if done and not (owner or found[0]["owner"]):
                values["owner"] = person
            self.store.update("follow_up", number, **values, person=person, changed=times.stamp(times.utc_now()))
