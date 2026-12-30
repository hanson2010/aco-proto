"""Collects the records for a task, gives each a number, and runs the read-only queries of the model."""
import json
import re

from ..pkg import cli, times
from ..pkg.errors import Refused, problem

MOST, LONGEST = 20, 600  # records of one query, and characters of one text in them
QUERIES = ("readings", "events", "relations", "runbooks", "incident", "incidents", "documents", "judgements")
DAY = 86400
MOMENT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


class Records:
    """passages(words): the passages that the person may see. unseen: kinds of documents that were held back.
    judgements(resource): earlier answers of the model about this resource that people judged."""

    def __init__(self, graph, signals, incidents, actions, run, passages, judgements=lambda resource: []):
        self.graph, self.signals, self.incidents, self.actions = graph, signals, incidents, actions
        self.paths, self.run, self.passages, self.found = graph.paths(), run, passages, {}
        self.judgements = judgements
        self.told = set()  # incidents that are among the records in full

    def local(self, value):
        """The same content with times as the airport reads them, without digits that nobody needs."""
        if isinstance(value, dict):
            return {name: self.local(item) for name, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.local(item) for item in value]
        if isinstance(value, float):
            return round(value, 2)
        if isinstance(value, str):
            return MOMENT.sub(lambda match: times.parse(match[0]).astimezone(self.graph.zone).strftime("%Y-%m-%d %H:%M:%S"),
                              value)[:LONGEST]
        return value

    def add(self, kind, resource=None, at=None, about=None, empty=False, **data):
        """about: what people read about this record: a text for each language, or a passage."""
        known = next((number for number, item in self.found.items()
                      if (item["kind"], item["resource"], item["at"], item["data"]) == (kind, resource, at, self.local(data))), None)
        if known:
            return known
        number, data = f"E{len(self.found) + 1}", self.local(data)
        names = {} if resource is None else {"resource": resource, "name": self.signals.resources[resource]["name"]}
        shown = {"number": number, "kind": kind, **names, **({"at": self.local(at)} if at else {}),
                 **{name: value for name, value in data.items() if name not in ("number", "kind")}}
        self.found[number] = {"kind": kind, "resource": resource, "at": at, "data": data, "about": about, "empty": empty,
                              "shown": shown, "text": json.dumps(shown, ensure_ascii=False)}
        return number

    # --- records of a run, a resource and an incident

    def situation(self):
        """The run as it stands now: its incidents, and the newest actions and open work orders."""
        incidents = [item for item in self.incidents.list(self.run) if item["state"] != "merged"]
        self.add("run", at=times.text(self.signals.run(self.run)["now"]), run=self.run,
                 open_incidents=sum(item["state"] == "open" for item in incidents), incidents=len(incidents))
        for item in sorted(incidents, key=lambda item: item["state"] != "open")[:MOST]:
            self.add("incident", item["cause"], item["opened"], about={"incident": item["number"]}, incident=item["number"],
                     confirmed=self._confirmed(item), cause_kind=item["cause_kind"],
                     **{name: item[name] for name in ("state", "priority", "result", "alerts")})
        for item in self.actions.list(self.run)[-MOST:]:
            self.add("action", item["targets"][0], item["at"], about=item["name"], action=item["number"], incident=item["incident"],
                     action_name=item["name"], state=item["state"], targets=item["targets"])
        for item in [item for item in self.actions.work_orders(self.run) if item["state"] == "open"][-MOST:]:
            self.add("order", item["resource"], work_order=item["number"], incident=item["incident"], due=item["due"], overdue=item["overdue"])

    def resource(self, name):
        """What the page of a resource shows: readings and events of the last hour, and its relations."""
        self.graph.show(name)
        for query in ("readings", "events", "relations") if self.run else ("relations",):
            self.query({"query": query, "resource": name, "since": "", "until": "", "words": ""})

    def incident(self, number):
        """Everything that ACO knows about an incident, without what is too long for a model."""
        shown = self.incidents.show(number)
        self.told.add(number)
        since, until = shown["first"], shown["closed_at"] or times.text(self.signals.run(shown["run"])["now"])
        self.add("incident", at=shown["opened"], incident=number, state=shown["state"], priority=shown["priority"],
                 first=since, until=until, result=shown["result"], alerts=len(shown["alerts"]), confirmed=self._confirmed(shown))
        for alert in shown["alerts"][:MOST]:
            self.add("alert", alert["resource"], alert["started"], metric=alert["metric"], alert=alert["kind"],
                     value=alert["value"], low=alert["low"], high=alert["high"], ended=alert["ended"],
                     declining=alert.get("declining"), about=self._metric(alert["resource"], alert["metric"], alert["value"]))
        if shown["candidates"]:  # so that the model does not repeat an answer that people found wrong
            self._judgements({"resource": shown["candidates"][0]["resource"]})
        for place, candidate in enumerate(shown["candidates"], 1):
            self.add("candidate", candidate["resource"], place=place, cause=candidate["kind"], score=candidate["score"],
                     checks={item["kind"]: item["state"] for item in candidate["checks"]}, explained=candidate["explained"])
            for item in candidate["evidence"][:MOST]:
                if item["kind"] in ("log", "trace"):
                    self.add(item["kind"], candidate["resource"], item.get("at"), about=item.get("text"),
                             **{name: value for name, value in item.items() if name not in ("kind", "at", "number")})
        trigger = shown["trigger"]
        if trigger["change"]:
            self._change(trigger["change"]["resource"], trigger["change"])
        else:
            self.add("trigger", state=trigger["state"])
        for item in shown["affected"][:MOST]:
            self.add("affected", item["resource"], state=item["state"])
        for item in (shown["failure"] or {}).get("fits", []):
            self.add("failure", shown["failure"]["resource"], about=item["name"], failure=item["failure"], failure_name=item["name"],
                     share=item.get("share"), signs=item.get("signs"))
        for item in shown["similar"]:
            self.add("earlier", incident=item["number"], about=None, **{name: item[name] for name in item if name != "number"})
        if shown["finding"]:
            self.add("finding", shown["cause"], shown["finding"]["at"], found=shown["finding"]["found"],
                     note=shown["finding"]["note"], about=shown["finding"]["note"])
        for item in self.actions.list(incident=number):
            self.add("action", item["targets"][0], item["at"], action=item["number"], runbook=item["runbook"], action_name=item["name"],
                     state=item["state"], targets=item["targets"], about=item["name"],
                     steps=[{"at": step["at"], "did": step["kind"], "reason": step["reason"]} for step in item["records"]])
        return shown

    @staticmethod
    def _confirmed(shown):
        found = shown["confirmed"]
        return found and {"cause": found["cause"], "kind": found["kind"], "by": found["by"]}

    def _metric(self, resource, metric, value):
        found = self.signals.known[resource].get(metric)
        return None if found is None or value is None else {"metric": metric, "value": value}

    def _change(self, resource, item):
        self.add("change", resource, item["at"], about=item["text"],
                 **{name: item[name] for name in ("text", "setting", "before", "after") if name in item})

    # --- queries of the model

    def query(self, asked):
        """Runs one query. Its records are added; a failed or empty one is a record of its own."""
        before, name = len(self.found), asked["query"]
        try:
            getattr(self, f"_{name}")(asked)
        except Refused as refusal:
            self.add("query", empty=True, asked=asked, result="failed", reason=refusal.problems[0][0].split(".")[-1])
            return
        if len(self.found) == before:
            self.add("query", empty=True, asked=asked, result="nothing found or already known")

    def _window(self, asked):
        now = self.signals.run(self.run)["now"]
        return cli.moment(asked["since"] or None, self.graph.zone, now - DAY // 24), \
            cli.moment(asked["until"] or None, self.graph.zone, now)

    def _readings(self, asked):
        resource = asked["resource"]
        for item in self.signals.evidence(self.run, resource, *self._window(asked))["metrics"]:
            self.add("readings", resource, item["at"], about=self._metric(resource, item["metric"], item["latest"]),
                     since=asked["since"], until=asked["until"],
                     **{name: item[name] for name in ("metric", "unit", "count", "lowest", "highest", "latest", "bad", "gaps")})

    def _events(self, asked):
        resource = asked["resource"]
        found = self.signals.evidence(self.run, resource, *self._window(asked))
        for kind in ("log", "trace", "alert"):
            if found[kind]["state"] == "unknown":
                self.add("query", empty=True, asked=asked, kind_of_event=kind, result="could not be read")
            for item in found[kind]["items"][-MOST:]:
                self.add(kind if kind != "alert" else "message", resource, item["at"], about=item.get("text"),
                         **{name: value for name, value in item.items() if name not in ("number", "at")})
        for item in found["change"]["items"][-MOST:]:
            self._change(resource, item)

    def _relations(self, asked):
        resource = asked["resource"]
        self.graph.show(resource)
        for direction, found in (("causes", self.paths.causes(resource)), ("affected", self.paths.affected(resource))):
            near = sorted(found, key=lambda other: (len(found[other]), other))[:MOST]
            if near:
                self.add("relations", resource, direction=direction,
                         resources=[{"id": other, "steps": len(found[other])} for other in near])

    def _runbooks(self, asked):
        kind = asked["resource"].split(":")[1] if asked["resource"].count(":") == 2 else None
        for name, item in self.actions.runbooks.found.items():
            if kind and kind not in item["when"].get("types", [kind]):
                continue
            self.add("runbook", about=item["name"], runbook=name, name=item["name"], when=item["when"], tier=item["tier"],
                     targets=item["targets"], does=item.get("do"), steps=item.get("steps", item.get("order")))

    def _incident(self, asked):
        numbers = re.findall(r"\d+", asked["words"])  # some models write more than the number
        if len(numbers) != 1:
            raise Refused(problem("refused.unknown_incident", number=asked["words"]))
        if int(numbers[0]) not in self.told:
            self.incident(int(numbers[0]))

    def _incidents(self, asked):
        resource = asked["resource"]
        self.graph.show(resource)
        for run in range(1, self.run + 1):
            for item in self.incidents.list(run):
                if item["cause"] == resource and item["state"] != "merged" and item["number"] not in self.told:
                    self.add("earlier", resource, item["opened"], incident=item["number"], state=item["state"],
                             cause=item["cause_kind"], result=item["result"], finding=self.incidents.finding(item["number"]))

    def _judgements(self, asked):
        resource = asked["resource"]
        self.graph.show(resource)
        for item in self.judgements(resource)[-MOST:]:
            self.add("judgement", resource, item.pop("at"), **item)

    def _documents(self, asked):
        for passage in self.passages(asked["words"]):
            self.passage(passage)

    def passage(self, item):
        return self.add(item["kind"], about={name: item[name] for name in ("named", "section", "text", "document")},
                        title=item["title"], section=item["section"], text=item["text"], document=item["document"])
