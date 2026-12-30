"""Decides who is told about an incident, and when. Each person gets each message once."""
import json

from .priority import LEVELS
from .store import dump

CHAIN = "supervisor", "duty-manager"  # who is told in turn when nobody acts. The engineers are told at first
REASONS = "escalated", "escalated_duty"


class Telling:
    def __init__(self, store, people, resources, settings):
        self.store, self.people, self.resources, self.settings = store, people, resources, settings

    def look(self, incident, now):
        """Sends what is due for an open incident that has a priority."""
        told, why = json.loads(incident["told"] or "null"), json.loads(incident["why"])
        resources = {alert["resource"] for alert in self.store.alerts(incident["number"])}
        state = {"priority": incident["priority"],
                 "safety": any(self.resources[item]["safety_critical"] for item in resources),
                 "unsafe": any(alert["kind"] == "unsafe" for alert in self.store.alerts(incident["number"]))}
        unsafe = state["unsafe"] and not (told or {}).get("unsafe")
        services = list(dict.fromkeys(item["service"] for item in why if "service" in item))  # most urgent first
        reason = None
        if told is None:
            if incident["again"]:
                reason = "again"
            elif incident["priority"] == "P0" or now - incident["since"] >= self.settings["first_message_s"]:
                reason = "new"
        elif LEVELS.index(state["priority"]) < LEVELS.index(told["priority"]):
            reason = "higher"
        elif state["safety"] and not told["safety"]:
            reason = "safety"
        elif unsafe:
            reason = "unsafe"
        if reason:
            names = self.people.fitting(incident["priority"], services, self._systems(resources))
            if not names and incident["priority"] in LEVELS[:2]:
                names = self.people.holding("supervisor")
            if unsafe:  # supervisors hear of it whatever they have chosen
                names = list(dict.fromkeys([*names, *self.people.holding("supervisor")]))
            self._send(names, incident, reason, services, now)
            self.store.update("incident", incident["number"], told=dump(state))
        limit = self.settings.get(f"take_minutes.{incident['priority']}")
        if not limit or incident["taken_by"]:
            return
        for step, role in enumerate(CHAIN, 1):  # after the same time again the next role is told, at once when nobody has the role before
            if incident["escalated"] < step and now - incident["since"] >= limit * 60 * (step if self.people.holding(CHAIN[0]) else 1):
                self._send(self.people.holding(role), incident, REASONS[step - 1], services, now)
                self.escalate(incident["number"], step, now, minutes=round((now - incident["since"]) / 60))

    def escalate(self, number, step, now, **about):
        """Records that the role of this step was told. about: minutes, or the work order that is late."""
        if self.people.holding(CHAIN[step - 1]):
            with self.store.change():
                self.store.update("incident", number, escalated=step)
                self.store.event(number, now, "escalated", to=CHAIN[step - 1], **about)

    def _systems(self, resources):
        """A system is a domain, a type or one resource."""
        found = set(resources)
        for item in resources:
            found |= {self.resources[item]["domain"], item.split(":")[1]}
        return found

    def _send(self, names, incident, reason, services, now):
        values = {"incident": str(incident["number"]), "priority": incident["priority"],
                  "services": [self.resources[service]["name"] for service in services]}
        self.people.send(names, incident["run"], f"{reason}:{incident['number']}:{incident['again']}:"
                         f"{incident['priority']}", now, (f"message.{reason}", values), incident["number"])

    def allowance(self, run, services, start, now):
        """One message for each period, about services without an open incident."""
        names = self.people.fitting("P2", services, {"IT", "APT", "service"})
        self.people.send(names, run, f"allowance:{start}", now, (
            "message.allowance", {"services": [self.resources[service]["name"] for service in sorted(services)]}))
