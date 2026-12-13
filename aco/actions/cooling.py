"""Proposals for the chilled water temperature: what would save energy, who approves it, and what it really saved.

A proposal is an action without an incident (number 0). Its rehearsal is a calculation with ACO's own model.
"""
import statistics

from ..pkg import times
from ..pkg.conditions import fill
from ..pkg.errors import problem
from . import risk

STEP, HOUR, DAY = 300, 3600, 86400
CHECK_S = HOUR
BEFORE_S = 4 * HOUR  # readings before a change that the model is compared with
LEAST = 6  # readings for each half of them
UNDECIDED = ("rehearsed", "approved_once", "risk_risen", "approved")


class CoolingAdvice:
    def __init__(self, actions):
        self.actions, self.signals, self.incidents = actions, actions.signals, actions.incidents
        self.cooling, self.store = actions.signals.cooling, actions.store
        self.looked = {}  # run -> the interval that was looked at last
        controller, units = self.cooling.controller, self.cooling.units.values()
        self.reach = {controller, *self.cooling.chillers, *(unit for group in units for unit in group)} if controller else set()
        # Equipment whose failure stops the plant. IT systems and places say little about it.
        self.behind = self.reach | {cause for resource in self.reach for cause in actions.paths.causes(resource)
                                    if cause.startswith("mec:")}

    @property
    def interval(self):
        return round(self.cooling.settings["interval_minutes"] * 60)

    # --- what to propose

    def _people(self, run, state):
        """The highest of the present count and the forecast for each area. None when a number is not known."""
        forecasts, found = self.signals.passengers.make(run), {}
        for area, item in state["areas"].items():
            values = [value["value"] for value in forecasts.get(area, {}).get("values", ())]
            if not values or item["people"] is None:
                return None
            found[area] = max(item["people"], *values)
        return found

    def _far(self, areas, occupied, margin):
        """How far the occupied areas are outside their ranges, all together."""
        return sum(sum(self.cooling.outside_range(values, margin).values()) for area, values in areas.items()
                   if area in occupied)

    def best(self, run):
        """The present state, the reason when there is nothing to propose, and the proposal."""
        state, settings = self.cooling.state(run), self.cooling.settings
        present = state["setting"]
        if None in (present, state["outside"]):
            return state, "no_readings", None
        known = self._people(run, state)
        people = known or {area: self.cooling.places[area]["limit"] / 2 if item["people"] is None else item["people"]
                           for area, item in state["areas"].items()}
        occupied = {area for area, item in state["areas"].items()
                    if item["occupied"] or people[area] > settings["occupied_from"]}
        low, high = self.cooling.range()
        high = min([high, *(setting - 1 for setting in self._failed(run))])
        now = self.cooling.expected(present, state["outside"], people)
        found = {water: self.cooling.expected(water, state["outside"], people) for water in range(round(low), round(high) + 1)}
        far = {water: self._far(item["areas"], occupied, True) for water, item in found.items()}
        if self._far(state["areas"], occupied, False) or self._far(now["areas"], occupied, False):
            setting = min(found, key=lambda water: (round(far[water], 3), found[water]["energy_kw"]))
            if setting != present and far[setting] < self._far(now["areas"], occupied, True) - 0.005:
                return state, None, self._shown(state, now, found[setting], setting, "comfort", people)
            return state, "no_help", None
        if known is None:
            return state, "old_data", None
        if self._disturbed(run):
            return state, "incident", None
        comfortable = [water for water in found if not far[water]]
        setting = min(comfortable, key=lambda water: found[water]["energy_kw"], default=present)
        if setting == present or 1 - found[setting]["energy_kw"] / now["energy_kw"] < settings["least_saving"]:
            return state, "no_saving", None
        return state, None, self._shown(state, now, found[setting], setting, "saving", people)

    def _failed(self, run):
        """Warmer settings that took an area out of its comfort range in the last day. The model was wrong about them."""
        since = self.signals.run(run)["now"] - DAY
        return [item["content"]["setting"]["to"] for item in self.store.proposals(run=run)
                if item["content"].get("setting") and item["at"] > since and item["content"]["setting"]["to"] > item["content"]["setting"]["from"]
                and any(step["kind"] == "check_failed" for step in self.store.steps(item["number"]))]

    def _disturbed(self, run):
        """Whether an open incident concerns the plant or what it needs."""
        return any(alert["resource"] in self.behind and alert["ended"] is None for incident in self.incidents.open(run)
                   for alert in self.incidents.show(incident["number"])["alerts"])

    @staticmethod
    def _shown(state, now, found, setting, purpose, people):
        before = state["setting"]
        return {"purpose": purpose, "from": int(before) if before == int(before) else before, "to": setting, "outside": state["outside"],
                "energy_kw": round(now["energy_kw"]), "new_energy_kw": round(found["energy_kw"]),
                "saving": round(1 - found["energy_kw"] / now["energy_kw"], 3),
                "areas": [{"area": area, "people": round(people[area]), **{name: round(values[name], 1) for name in (
                    "temperature", "humidity", "co2")}} for area, values in found["areas"].items()]}

    # --- called in each step of a run

    def look(self, run, now):
        """Every interval an open proposal ends, and a new one is made if it helps. Returns whether people have to decide."""
        started = self.signals.run(run)["started"]
        place = (now - started) // self.interval
        if self.looked.get(run, 0) == place or self.store.mode()["mode"] != "act" or not self.cooling.part_of(run):
            return False
        first, self.looked[run] = run not in self.looked, place  # first: also when the program was started again
        mine = [item for item in self.store.proposals(run=run) if item["content"].get("setting")]
        if first and now - started - place * self.interval >= STEP:
            return False  # this interval has been looked at before
        for item in mine:
            if item["state"] in UNDECIDED and item["at"] < started + place * self.interval:
                self.actions.record(item, "expired", now)
        if any(item["state"] in ("started", "carried_out") for item in mine):
            return False  # the check of the last change comes first
        if any(item["at"] >= started + place * self.interval for item in mine):
            return False
        _, _, found = self.best(run)
        return bool(found) and self.propose(run, found, now)

    def propose(self, run, found, now):
        """A setting that the equipment does not allow is refused before anybody is asked. Returns whether people can decide."""
        controller, after, before = self.cooling.controller, f"{found['to']:g}", f"{found['from']:g}"
        name, back = (fill(self.cooling.settings[step], {"value": value}) for step, value in (("step", after), ("undo_step", before)))
        content = {"runbook": "chilled-water", "name": name, "cause": controller, "kind": None, "change": None, "score": 1,
                   "targets": [controller], "tier": "T3" if self.signals.resources[controller]["safety_critical"] else "T2",
                   "do": f"set_water_temperature={after}", "undo": f"set_water_temperature={before}", "steps": [name],
                   "undo_steps": [back],
                   "standby": None, "interrupts": False, "most_targets": 1, "wait_s": 0, "check_s": CHECK_S, "services": {},
                   "affected": [], "line": None, "goals": None, "reaches": sorted(self.reach), "setting": found}
        proposal = self.actions.record_proposal(run, 0, content, now)
        reason = self.refusal(proposal)
        if reason:
            self.actions.record(proposal, "not_allowed", now, reason=reason)
            return False
        self.actions.record(proposal, "rehearsed", now, result={"recovered": True}, found=self.risk(proposal, now))
        return True

    def refusal(self, proposal, covers=lambda resource: True):
        """Why the setting must not be changed now, or None."""
        content, number = proposal["content"], str(proposal["number"])
        (low, high), target = self.cooling.range(), content["targets"][0]
        if self.store.mode()["mode"] == "advice":
            return problem("refused.advice_only", number=number)
        if not low <= content["setting"]["to"] <= high:
            return problem("refused.setting_range", number=number, value=content["setting"]["to"], low=low, high=high)
        area = self.actions.fire_area(proposal)
        if area:
            return self.actions.fire_reason("action.fire_alarm", area)
        if not covers(target):
            return problem("refused.action_outside", number=number, id=target)
        blocked = self.store.blocked()
        if target in blocked:
            return problem("refused.action_blocked", number=number, id=target, action=str(blocked[target]))
        present = self.cooling.state(proposal["run"])["setting"]
        if present is not None and present != content["setting"]["from"]:
            return problem("refused.action_outdated", number=number)
        return None

    def risk(self, proposal, now):
        content, run = proposal["content"], proposal["run"]
        found = risk.evaluate(content, [self.signals.resources[content["targets"][0]]], {}, set(),
                              self.signals.flight_load(run, now), True)
        unknown = self.actions.fire_area(proposal, "unknown")
        if unknown:
            found = {**found, "level": "high", "factors": {**found["factors"], "fire_unknown": unknown}}
        return {**found, "waiting": {"failing": [], "remaining": None, "later": None, "load": None}}

    def go_on(self, proposal, now, site):
        """Carries out what was approved and checks it for an hour. Returns whether people have to decide again."""
        state, content, record = proposal["state"], proposal["content"], self.actions.record
        if state == "approved":
            reason, found = self.refusal(proposal, site.covers), self.risk(proposal, now)
            if reason:
                record(proposal, "not_allowed", now, reason=reason)
            elif len(self.actions.approved_by(proposal)) < risk.approvals(content["tier"], found["level"]):
                record(proposal, "risk_risen", now, found=found)
                return True
            else:
                record(proposal, "started", now, found=found)
                if site.carry_out(content["do"], content["targets"][0], content["steps"][0]):
                    record(proposal, "carried_out", now)
                else:
                    record(proposal, "not_completed", now)
                    self._undo(proposal, now, site)
        elif state == "started":  # the program ended before the result was known
            record(proposal, "interrupted", now)
            self._undo(proposal, now, site)
        elif state == "carried_out":
            began = next(step["at"] for step in self.store.steps(proposal["number"]) if step["kind"] == "carried_out")
            worse = self._worse(proposal["run"], began, now) if now % STEP < 60 else None
            if worse:
                record(proposal, "check_failed", now, result={"recovered": False, **worse})
                self._undo(proposal, now, site)
            elif now >= began + CHECK_S:
                record(proposal, "verified", now, result=self.result(proposal, began, now))
        return False

    def _undo(self, proposal, now, site):
        content, target = proposal["content"], proposal["content"]["targets"][0]
        area = self.actions.fire_area(proposal)
        if area:  # nothing is changed while people may be near it
            reason = self.actions.fire_reason("action.fire_alarm", area)
            self.actions.record(proposal, "not_recovered", now, reason=reason)
            self.actions.order(proposal, "work_order.fire_not_undone", now, steps=content["undo_steps"], values=reason[1],
                               urgent=True)
        elif site.carry_out(content["undo"], target, content["undo_steps"][0]):
            self.actions.record(proposal, "undone", now)
        else:
            self.actions.record(proposal, "undo_failed", now)
            self.actions.block(proposal, target)
            self.actions.order(proposal, "work_order.undo_failed", now, steps=content["undo_steps"], urgent=True)

    def _worse(self, run, began, now):
        """The first value of an occupied area that was in its comfort range at the change and is not any more, or None."""
        before, after = self.cooling.state(run, began), self.cooling.state(run, now)
        for area, values in after["areas"].items():
            if values["occupied"]:
                were = self.cooling.outside_range(before["areas"][area])
                for name in self.cooling.outside_range(values):
                    if name not in were:
                        return {"area": area, "metric": name, "value": round(values[name], 1),
                                "range": self.cooling.settings["comfort"][name]}
        return None

    # --- what it saved

    def result(self, proposal, began, until):
        """The energy used, what the model expects for the earlier setting, and the error of the model before the change.

        The model is scaled to the earlier half of the readings before the change. Its error is that of the later half.
        """
        run, water = proposal["run"], proposal["content"]["setting"]["from"]

        def pairs(since, end, setting=None):
            found = [self.cooling.explained(run, at, setting) for at in range(since, end, STEP)]
            return [item for item in found if item]

        earlier, after = pairs(began - BEFORE_S, began), pairs(began + STEP, until + 1, water)
        kept = [not self.cooling.outside_range(area) for at in range(began + STEP, until + 1, STEP)
                for area in self.cooling.state(run, at)["areas"].values() if area["occupied"]]
        result = {"recovered": True, "comfort": round(sum(kept) / len(kept), 2) if kept else None,
                  "used_kwh": None, "expected_kwh": None, "saving": None, "error": None, "clear": False}
        half = len(earlier) // 2
        if half < LEAST or len(after) < LEAST:
            return result
        scale = sum(measured for _, measured in earlier[:half]) / sum(expected for expected, _ in earlier[:half])
        error = abs(sum(measured for _, measured in earlier[half:]) / sum(expected for expected, _ in earlier[half:]) / scale - 1)
        hours = (until - began) / HOUR
        used = statistics.fmean(measured for _, measured in after) * hours
        expected = scale * statistics.fmean(value for value, _ in after) * hours
        saving = 1 - used / expected
        return {**result, "used_kwh": round(used), "expected_kwh": round(expected), "saving": round(saving, 3),
                "error": round(error, 3), "clear": saving > error}

    # --- for people

    def view(self, run):
        """Setting, comfort, energy, what is open, and what ACO would propose now. None without readings of a plant."""
        if not self.cooling.part_of(run):
            return None
        (state, reason, found), (low, high) = self.best(run), self.cooling.range()
        waiting = [item["number"] for item in self.store.proposals(run=run) if item["content"].get("setting")
                   and item["state"] in (*UNDECIDED, "carried_out")]
        return {**state, "low": low, "high": high, "comfort": self.cooling.settings["comfort"],
                "areas": [{"area": area, **{name: value if value is None or name == "occupied" else round(value, 1)
                                            for name, value in values.items()},
                           "outside": sorted(self.cooling.outside_range(values))} for area, values in state["areas"].items()],
                "proposal": found, "reason": reason, "waiting": waiting, "mode": self.store.mode()["mode"],
                "source": self.cooling.settings["source"]}

    def results(self, run):
        """Every change that was carried out."""
        found = []
        for proposal in self.store.proposals(run=run):
            steps = {step["kind"]: step for step in self.store.steps(proposal["number"])}
            if proposal["content"].get("setting") and "carried_out" in steps:
                last = steps.get("verified") or steps.get("check_failed")
                found.append({"number": proposal["number"], "at": times.text(steps["carried_out"]["at"]),
                              "state": proposal["state"], "from": proposal["content"]["setting"]["from"],
                              "to": proposal["content"]["setting"]["to"], "result": last and last["result"]})
        return found
