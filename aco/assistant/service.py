"""What the command line may use of the assistant."""
import json
import re
from pathlib import Path

from ..pkg import i18n, times
from ..pkg.errors import Refused, problem
from ..pkg.files import is_text
from ..people.service import ACO, ROLES
from . import asking, checks, forms, knowledge, reports, search
from .connection import Model, read_settings
from .documents import read_documents
from .records import Records
from .store import Store, dump

PARTS = reports.PARTS
TALK = 3  # earlier questions of a conversation that go with the next one
DETAILS = ("name", "title", "version", "owner", "date", "language", "role", "outside")  # of a document


class Assistant:
    def __init__(self, database, catalogue, graph, signals, incidents, actions, simulation, reviews, create=False):
        self.graph, self.signals, self.incidents, self.actions = graph, signals, incidents, actions
        self.simulation, self.reviews, self.people, self.catalogue = simulation, reviews, graph.people, Path(catalogue)
        self.settings = read_settings(catalogue)
        self.store = Store(database, create=create)
        self.model = Model(self.settings)

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.store.close()

    # --- state

    def state(self):
        """on, off or not_set."""
        return "not_set" if not self.settings["base_url"] else "on" if self.store.on() else "off"

    def shown(self):
        uses = self.store.uses()
        return {"state": self.state(), **{name: self.settings[name] for name in ("format", "base_url", "model", "outside", "by_itself")},
                "key": bool(self.model.key), "uses": len(uses),
                **{name: sum(item["judged"] == name for item in uses) for name in ("right", "wrong")},
                "sent": sorted({kind for item in uses if item["outside"] for kind in item["sent"]}),
                "documents": [{name: item[name] for name in DETAILS} for item in self.store.documents()]}

    def switch(self, on, person):
        person = self.people.need(person, "manage", "assistant")
        self.store.add("switch", used=int(on), at=times.stamp(times.utc_now()), person=person)

    # --- documents

    def load_documents(self, folder, person):
        """Replaces all documents in use, or none when anything is wrong with one of them."""
        person = self.people.need(person, "data", "load-documents", folder)
        found, now, result = read_documents(folder), times.stamp(times.utc_now()), {"new": [], "unchanged": []}
        known = {(item["name"], item["version"]): item for item in self.store.documents(in_use=False)}
        changed = [name for name, item in found.items() if (old := known.get((name, item["version"])))
                   and any(json.loads(dump(item[part])) != old[part] for part in item)]
        if changed:  # two texts with the same version could not be told apart
            raise Refused(*(problem("refused.same_version", name=name, version=found[name]["version"]) for name in changed))
        with self.store.change():
            self.store.db.execute("UPDATE assistant_document SET in_use = 0")
            for name, item in found.items():
                old = known.get((name, item["version"]))
                if old:
                    self.store.update("document", old["number"], in_use=1)
                else:
                    self.store.add("document", **{**item, "outside": int(item["outside"]), "sections": dump(item["sections"])},
                                   name=name, in_use=1, person=person, loaded=now)
                result["unchanged" if old else "new"].append(name)
        return result

    def _passages(self):
        yield from knowledge.of_documents(self.store.documents())
        yield from knowledge.of_failures(self.incidents.failures())
        yield from knowledge.of_runbooks(self.actions.runbooks.found)
        closed = []
        for item in self.reviews.list():
            shown = self.incidents.show(item["incident"])
            change, finding = shown["trigger"]["change"], shown["finding"] or {"name": None, "note": None}
            closed.append({**{name: item[name] for name in ("incident", "cause", "kind")},
                           "change": change and change["text"], "found": finding["name"], "note": finding["note"],
                           "lessons": [record["text"] for record in self.reviews.show(item["incident"])["records"]
                                       if record["state"] == "accepted"]})
        texts = [i18n.Translator(tag) for tag in i18n.offered()] if closed else []
        yield from knowledge.of_incidents(closed, self.signals.resources, lambda kind: {
            t.tag: t("assistant.incident" if kind == "incident" else f"cause.{kind}") for t in texts})

    def search(self, question, person, more=(), outside=False):
        """(passages, whether others need another role, titles that may not be sent outside)."""
        role = ROLES.index(self.people.person(person)["role"])
        every = list(self._passages())
        mine = [item for item in every if ROLES.index(item["role"]) <= role]
        found = search.find(question, mine, more)
        return ([item for item in found if item["outside"] or not outside],
                not found and bool(search.find(question, every, more)),
                sorted({item["title"] for item in found if outside and not item["outside"]}))

    # --- uses of the model

    def _use(self, task, subject, person, language, records=None, about=None, reader=None):
        """Asks the model and stores what was sent and received. Returns the number of this use and the answer or None."""
        if self.state() != "on":
            raise Refused(problem(f"refused.assistant_{self.state()}"))
        people = [(item["name"], item["role"]) for item in self.people.list()]
        result = asking.use(self.model, task, records, language, people, about, reader)
        found = records.found if records else {}
        number = self.store.add(
            "use", task=task, subject=subject, at=times.stamp(times.utc_now()), person=person, language=language["tag"],
            model=self.settings["model"], outside=int(self.settings["outside"]), seconds=result["seconds"],
            state=result["state"], sent=dump(sorted({item["kind"] for item in found.values()} or {"question"})),
            input=dump(result["input"]), output=dump(result["output"]), result="null",
            records=dump({key: {name: item[name] for name in ("kind", "resource", "at", "about", "empty", "data")}
                          for key, item in found.items()}))
        return number, result["answer"]

    def _keep(self, number, result):
        self.store.update("use", number, result=dump(result))
        return self.answer(number)

    def _judged(self, statements, records, most=None):
        """Every statement with its check; with most, only so many, those with support first."""
        found = [checks.judge(item, records.found, self.signals.resources) for item in statements]
        return found if most is None else sorted(found, key=lambda item: bool(item["unsupported"]))[:most]

    def readable(self, text, records, t):
        """A text of the model without the numbers of records and the identifiers of resources."""
        resources = self.signals.resources
        return checks.readable(text, records, lambda kind: t(f"assistant.{kind}"),
                               lambda item: item in resources and t.content(resources[item]["name"]), t("assistant.comma"))

    def _records(self, run, person):
        return Records(self.graph, self.signals, self.incidents, self.actions, run,
                       lambda words: self.search(words, person, outside=self.settings["outside"])[0], self._judgements)

    def _judgements(self, resource):
        """Earlier answers that name this resource and that people judged, with the cause that people confirmed."""
        found = []
        for use in self.store.judged():
            result, incident = use["result"], int(use["subject"]) if (use["subject"] or "").isdigit() else None
            shown = incident and use["task"] in ("explain", "suggest") and self.incidents.show(incident)
            cause = shown and (shown["confirmed"] or {}).get("cause")
            if resource not in json.dumps(result) and cause != resource:
                continue
            said = {name: result[name] for name in ("cause", "kind", "runbook", "targets") if name in result}
            found.append({"use": use["number"], "task": use["task"], "at": use["at"], "incident": incident, "answer": said,
                          "people_judged": use["judged"], "confirmed_cause": cause or None})
        return found

    def answer(self, number):
        """One use with its records and its checked result."""
        return self.store.uses(number)[0]

    def answers(self):
        return self.store.uses()

    def judge(self, number, right, person):
        person = self.people.need(person, "work", "judge", number)
        if self.answer(number)["state"] != "answered":
            raise Refused(problem("refused.nothing_to_judge", number=str(number)))
        self.store.update("use", number, judged="right" if right else "wrong", judged_by=person)

    def _incident(self, number, *states):
        shown = self.incidents.show(number)
        if shown["state"] not in states:
            raise Refused(problem(f"refused.incident_{shown['state']}", number=str(number)))
        return shown

    # --- tasks

    def explain(self, incident, person, language, mark=True):
        """The cause that the model suggests, next to the ranking. It never changes the ranking.

        mark: whether another cause makes the incident need the confirmation of a person.
        """
        person = self.people.need(person, "work", "explain", incident, escalated=self.incidents.escalated(incident))
        shown = self._incident(incident, "open", "closed")
        records = self._records(shown["run"], person)
        records.incident(incident)
        number, answer = self._use("explain", str(incident), person, language, records)
        if answer is None:
            return self._keep(number, None)
        supports, against = (self._judged(answer[name], records, forms.MOST[name]) for name in ("supports", "against"))
        cause, dropped = "unknown" if answer["kind"] == "unknown" else answer["cause"], None
        if cause != "unknown":
            dropped = "resource" if cause not in self.signals.resources else \
                "support" if all(item["unsupported"] for item in supports) else None
        first, unknown = (shown["confirmed"] or shown)["cause"], shown["result"] == "unknown" and not shown["confirmed"]
        differs = not dropped and cause not in ("unknown", first) and not unknown
        result = {"cause": cause, "kind": answer["kind"], "dropped": dropped, "supports": supports, "against": against,
                  "missing": answer["missing"][:forms.MOST["missing"]], "separating_check": answer["separating_check"],
                  "first": None if unknown else first, "confidence": shown["confidence"],
                  "needs_person": bool(mark and differs and shown["state"] == "open" and not shown["confirmed"])}
        if result["needs_person"]:
            self.incidents.need_confirmation(incident, cause, answer["kind"], number)
        return self._keep(number, result)

    def ask(self, question, person, language, incident=None, resource=None, run=None, after=None):
        """Passages, and with a model an answer from them and from the records of the run.

        incident, resource, run: what the person looks at. after: the earlier answer that this question goes on from.
        """
        person, question = self.people.need(person, "see", "ask"), question.strip()
        if not question:
            raise Refused(problem("refused.no_question"))
        about = {"question": question, "earlier": self._talk(after, person)} if after else question
        if incident is not None:
            run = self.incidents.run_of(self.incidents.current(incident))
        state, more, number = self.state(), [], None
        if state == "on":  # search words in both languages, as the passages may be in the other one
            number, answer = self._use("words", question, person, language, about=about)
            more = [" ".join(answer[name]) for name in ("english", "chinese") if answer[name]] if answer else []
            state = (self._keep(number, answer) if answer else self.answer(number))["state"]
        found, held, inside = self.search(question, person, more, self.settings["outside"] and state == "answered")
        result = {"held_back": held, "not_sent": inside, "statements": None, "passages": [
            {name: item[name] for name in ("kind", "named", "text", "section", "document")} for item in found]}
        records = self._records(self.signals.run(run)["number"] if run or self.simulation.runs() else 0, person)
        if state == "answered":
            for item in found:
                records.passage(item)
            if records.run:
                records.situation()
            if incident is not None:
                records.incident(incident)
            if resource is not None:
                records.resource(resource)
        if not records.found:
            return {"number": number, "task": "ask", "state": state, "records": {}, "result": result}
        number, answer = self._use("ask", question, person, language, records, about=about)
        if answer:
            result["statements"] = self._judged(answer["statements"], records)
        return self._keep(number, result)

    def _talk(self, number, person):
        """The last questions and answers of a conversation, the oldest first. Nobody goes on from the answers of others."""
        found = []
        for use in reversed(self.store.uses()):
            if use["number"] <= number and use["task"] == "ask" and use["person"] == person and use["state"] == "answered":
                result = self.answer(use["number"])["result"]
                found.append({"question": use["subject"], "answer": [item["text"] for item in (result or {}).get("statements") or []]})
            if len(found) == TALK:
                break
        return found[::-1]

    def by_itself(self, run):
        """What ACO now asks the LLM by itself in act mode, or None: explain an incident whose cause the rules leave to people, or
        suggest an action where no runbook fits or the action did not help. Each once, for a few incidents of a run, and only
        when alerts have settled. The answer never confirms, approves or starts anything."""
        if self.state() != "on" or self.actions.mode()["mode"] != "act":
            return None
        asked = {(item["task"], item["subject"]) for item in self.store.uses() if item["task"] in ("explain", "suggest")}
        own = {item["subject"] for item in self.store.uses() if item["person"] == ACO}
        now, moving = self.signals.run(run)["now"], {item["number"]: item for item in self.incidents.open(run)}
        found = [item for item in self.incidents.list(run) if item["state"] in ("open", "closed") and item["cause_kind"] != "alarm"]
        own &= {str(item["number"]) for item in found}
        wanted = []
        for item in found:
            number, state = item["number"], moving.get(item["number"])
            if len(own | {str(number)}) > self.settings["by_itself"]:
                continue
            over = state is None or state["window_closed"]
            if not over and now - state["raised"] < self.actions.settings["settled_s"]:
                continue
            if self.incidents.needs_person({**self.incidents.show(number), "state": "open"}):
                if over or item["result"] != "unknown":  # until then the rules may still find it
                    wanted.append(("explain", item))
            elif state and not self.signals.resources[(item["confirmed"] or item)["cause"]]["safety_critical"] \
                    and (over or item["confirmed"]) and (state["again"] or self.actions.helpless(number)):
                wanted.append(("suggest", item))
        wanted = [(task, item) for task, item in wanted if (task, str(item["number"])) not in asked]
        first = min(wanted, key=lambda one: (one[0] != "explain", one[1]["priority"] or "P9", one[1]["number"]), default=None)
        return first and (first[0], first[1]["number"])

    def by_aco(self, task, incident, language):
        """Asks what by_itself found."""
        return {"explain": self.explain, "suggest": self.suggest}[task](incident, ACO, language)

    def suggest(self, incident, person, language):
        """An existing runbook, or the draft of a new one. While the incident is open, an existing one goes the usual way to a supervisor."""
        person = self.people.need(person, "work", "suggest", incident, escalated=self.incidents.escalated(incident))
        shown = self._incident(incident, "open", "closed")
        records, closed = self._records(shown["run"], person), shown["state"] == "closed"
        records.incident(incident)
        if closed:
            self._closed(records, incident)
        records.query({"query": "runbooks", "resource": "", "since": "", "until": "", "words": ""})
        number, answer = self._use("suggest", str(incident), person, language, records)
        if answer is None:
            return self._keep(number, None)
        reasons, name = self._judged(answer["reasons"], records), answer["runbook"]
        found = self.actions.runbooks.found.get(name)
        result = {"runbook": name or None, "targets": answer["targets"], "name": found and found["name"], "reasons": reasons,
                  "refused": None, "draft": None, "exists": bool(closed and found)}
        if (name or answer["draft"]) and all(item["unsupported"] for item in reasons):
            result["refused"] = problem("refused.no_support")
        elif name and not found:
            result["refused"] = problem("refused.unknown_runbook", name=name)
        elif name and not closed:
            try:
                self.actions.request(incident, name, person, suggested=answer["targets"])
            except Refused as refusal:
                result["refused"] = refusal.problems[0]
        elif not name and answer["draft"]:
            wrong = self._wrong_draft(answer["draft_name"], answer["draft"])
            if wrong:
                result["refused"] = problem("refused.bad_draft", items=", ".join(wrong))
            else:
                result["draft"] = self.store.add("draft", use=number, kind="runbook", content=dump(
                    {"name": answer["draft_name"], "incident": incident, "runbook": json.loads(answer["draft"])}))
        return self._keep(number, result)

    def _wrong_draft(self, name, text):
        """The parts of a drafted runbook that are wrong."""
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or name in self.actions.runbooks.found:
            return ["draft_name"]
        try:
            return self.actions.check_runbook(json.loads(text) if isinstance(text, str) else text)
        except ValueError:
            return ["JSON"]

    def lessons(self, since, person, language):
        """Drafts of what could prevent several closed incidents since a date."""
        person = self.people.need(person, "work", "lessons")
        closed = self._closed_since(since)
        if len(closed) < 2:
            raise Refused(problem("refused.few_incidents", since=since))
        records, failures = self._records(max(item["run"] for item in closed), person), self.incidents.failures()
        for item in closed:
            self._closed(records, item["incident"])
        for item in failures:
            records.add("failure", failure=item["failure"], name=item["name"], signs=item["signs"], about=item["name"])
        number, answer = self._use("lessons", since, person, language, records)
        if answer is None:
            return self._keep(number, None)
        known = {item["incident"] for item in closed}, {item["failure"] for item in failures}
        result = {"drafts": [], "dropped": []}
        for item in answer["drafts"]:
            content = {"kind": item["kind"], "incidents": sorted(set(item["incidents"])), "failure": item["failure"] or None,
                       "text": {"en": item["english"], "zh-CN": item["chinese"]}, "reasons": self._judged(item["reasons"], records)}
            reason = self._against(content, *known)
            if reason:
                result["dropped"].append({"text": content["text"], "reason": reason})
            else:
                result["drafts"].append(self.store.add("draft", use=number, kind="lesson", content=dump(content)))
        return self._keep(number, result)

    def _against(self, content, incidents, failures):
        """Why a drafted lesson is not offered, or None. A declined one needs new incidents."""
        mine = set(content["incidents"])
        if len(mine) < 2 or not mine <= incidents:
            return "incidents"
        if not is_text(content["text"]):
            return "text"
        if (content["kind"] == "failure_change") != (content["failure"] in failures):
            return "failure"
        if all(item["unsupported"] for item in content["reasons"]):
            return "support"
        for draft in self.store.drafts():
            other = draft["content"]
            if draft["kind"] == "lesson" and (other["kind"], other["failure"]) == (content["kind"], content["failure"]) \
                    and mine <= set(other["incidents"]):
                return "declined" if draft["state"] == "declined" else "known"
        return None

    def _closed_since(self, since):
        day = times.parse(since)
        if day is None or len(since) != 10:
            raise Refused(problem("refused.bad_date", value=since))
        since = times.stamp(day.replace(tzinfo=self.graph.zone))
        return [item for item in self.reviews.list() if item["closed_at"] >= since]

    def _closed(self, records, number):
        """One record that sums up a closed incident."""
        shown, review = self.incidents.show(number), self.reviews.show(number)
        change, cause, response = shown["trigger"]["change"], review["cause"], review["response"]
        records.add("closed", cause["resource"], shown["opened"], incident=number, priority=shown["priority"],
                    cause=cause["kind"], sure=cause["sure"], about={"incident": number},
                    change=change and {name: change.get(name) for name in ("at", "resource", "text", "setting")},
                    finding=review["finding"] and {name: review["finding"][name] for name in ("found", "note")},
                    detected_minutes=reports.minutes(response["detected_s"]),
                    recovered_minutes=reports.minutes(response["recovered_s"]),
                    records=[{name: item[name] for name in ("kind", "text", "state")} for item in review["records"]])

    def report(self, person, language, view, incident=None, since=None):
        """A report, which needs no decision. ACO takes the figures from its results, and refuses a text with other ones."""
        person = self.people.need(person, "work", "draft-report", incident or since)
        numbers = [incident] if incident else [item["incident"] for item in self._closed_since(since)]
        if not numbers:
            raise Refused(problem("refused.no_closed", since=since))
        facts = [{"review": self.reviews.show(number), "shown": self.incidents.show(number),
                  "flights": self.incidents.flights(number), "actions": self.actions.list(incident=number)} for number in numbers]
        records = self._records(max(item["shown"]["run"] for item in facts), person)
        for number in numbers:
            self._closed(records, number)
        if incident:
            records.incident(incident)
        figures = reports.figures(facts)
        records.add("figures", **figures)
        number, answer = self._use("report", str(incident or since), person, language, records, reader=view)
        if answer is None:
            return self._keep(number, None)
        parts = {part: self._judged(answer[part], records) for part in PARTS[view]}
        every = [item for part in parts.values() for item in part]
        content = {"view": view, "incident": incident, "since": since, "figures": figures,
                   "parts": {part: [item for item in found if not item["unsupported"]] for part, found in parts.items()}}
        result = {**content, "differences": [item for item in every if item["unsupported"] == "figure"],
                  "left_out": sum(item["unsupported"] not in (None, "figure") for item in every), "draft": None}
        if not result["differences"] and any(content["parts"].values()):
            result["draft"] = self.store.add("draft", use=number, kind="report", content=dump(content))
        return self._keep(number, result)

    # --- drafts

    def drafts(self):
        return self.store.drafts()

    def draft(self, number):
        return self.store.drafts(number)[0]

    def accept_draft(self, number, person, owner=None, due=None):
        """Puts a draft into effect. Returns the follow-up work of a lesson, or the name of a runbook."""
        draft = self._undecided(number)
        person = self.people.need(person, "decide", "accept-draft", number)
        content, result = draft["content"], None
        if draft["kind"] == "runbook":
            wrong, result = self._wrong_draft(content["name"], content["runbook"]), content["name"]
            if wrong:
                raise Refused(problem("refused.bad_draft", items=", ".join(wrong)))
            self.actions.save_runbook(result, content["runbook"], person)
        elif draft["kind"] == "lesson":
            result = self.reviews.add_lesson(content["kind"], content["incidents"], content["text"], person, owner, due)
        self._decide(number, "accepted", person)
        return result

    def decline_draft(self, number, reason, person):
        person = self.people.need(person, "decide", "decline-draft", number)
        if not (reason or "").strip():
            raise Refused(problem("refused.no_reason"))
        self._undecided(number)
        self._decide(number, "declined", person, reason.strip())

    def _undecided(self, number):
        draft = self.draft(number)
        if draft["kind"] == "report":
            raise Refused(problem("refused.report_decided", number=str(number)))
        if draft["state"] != "proposed":
            raise Refused(problem(f"refused.draft_{draft['state']}", number=str(number)))
        return draft

    def _decide(self, number, state, person, reason=None):
        self.store.update("draft", number, state=state, person=person, reason=reason, decided=times.stamp(times.utc_now()))

    # --- comparison with the rules

    def compare(self, run, language):
        """What the rules and the model say about the incident that the run's score judges, in a run whose cause is known. ACO asks by itself."""
        scenario = next(item["scenario"] for item in self.simulation.runs() if item["run"] == run)
        named = self.simulation.judged(self.simulation.files.scenario(scenario)["expected"], run)[1]
        if not named:
            return {"scenario": scenario, "state": "no_incident", "rules": None, "model": None}
        shown = self.incidents.show(named["number"])
        stated = [(item["resource"], item["kind"]) for item in shown["candidates"]] + \
            [(item["resource"], item["state"]) for item in shown["affected"]]
        rules = self.simulation.judge(scenario, None if shown["result"] == "unknown" else shown["candidates"][0]["resource"], stated)
        use = self.explain(named["number"], ACO, language, mark=False)
        result, found = use["result"], None
        if result:
            cause = None if result["cause"] == "unknown" or result["dropped"] else result["cause"]
            found = self.simulation.judge(scenario, cause, [(result["cause"], result["kind"])])
        return {"scenario": scenario, "state": use["state"], "rules": rules, "model": found}
