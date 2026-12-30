"""Names of resources, metrics and times in the language of the screen."""
from . import cli


class Words:
    def __init__(self, signals, screen, day=None):
        self.signals, self.t, self.screen, self.day = signals, screen.t, screen, day

    def resource(self, identifier):
        return self.t("incident.resource", name=self.t.content(self.signals.resources[identifier]["name"]),
                      id=identifier)

    def name(self, identifier):
        return self.t.content(self.signals.resources[identifier]["name"])

    def metric(self, identifier, metric):
        found = self.signals.known[identifier].get(metric)
        return self.t.content(found.name) if found else metric

    def amount(self, identifier, metric, value):
        return cli.amount(self.t, value, self.signals.known[identifier][metric].unit)

    def flight(self, item):
        """One line about a flight."""
        t = self.t
        return t("flights.line", number=item["number"], time=self.screen.time(item["expected"]),
                 kind=t(f"flights.{item['kind']}"), gate=self.name(item["gate"]), state=t(f"flights.{item['state']}"),
                 passengers=item["passengers"])

    def event(self, item):
        """What an event of an incident says, without its time."""
        t, values = self.t, {"person": item["person"]}
        if item["kind"] == "priority":
            values |= {"before": item["before"] or "–", "after": item["after"]}
        elif item["kind"] == "escalated":
            return self.escalated(item)
        elif item["kind"] == "reported":
            values |= {"service": self.name(item["service"]), "text": item["text"]}
        elif item["kind"] in ("check_sent", "ruled_out"):
            values["resource"] = self.name(item["resource"])
        elif item["kind"] == "refused":
            values["name"] = item["runbook"]
        elif item["kind"] == "action":
            values |= {"number": item["action"], "name": t.content(item["name"]), "did": t(f"action.did_{item['did']}")}
            if item["person"]:
                values["did"] = t("action.by", text=values["did"], person=item["person"])
        elif item["kind"] == "closed" and item.get("note"):
            values["text"] = item["note"]
        key = item["kind"]
        if key == "closed" and item["person"]:
            key = "closed_note" if item.get("note") else "closed_by"
        return t(f"event.{key}", **values)

    def escalated(self, item):
        """Who was told that nobody acts, and why. Older events name nobody: then it was the admins."""
        if "order" in item:
            return self.t("event.escalated_order", number=item["order"])
        return self.t({"supervisor": "event.escalated_supervisor", "duty-manager": "event.escalated_duty"}.get(item.get("to"), "event.escalated"),
                      minutes=item["minutes"])

    def left(self, resource, left):
        """The estimated time until a worn resource reaches its limit."""
        return self.t("condition.left" if left["latest"] else "condition.left_open",
                      metric=self.metric(resource, left["metric"]), earliest=self.screen.time(left["earliest"]).date(),
                      latest=self.screen.time(left["latest"]).date() if left["latest"] else "", days=left["days"],
                      count=left["readings"])

    def advice(self, found):
        """When to step in for worn equipment, with the expected costs."""
        t, at = self.t, found.get("at") or found.get("by")
        yield t(f"advice.{found['do']}_{found['reason']}", time=self.screen.time(at) if at else "",
                until=self.screen.time(found["until"]) if found.get("until") else "",
                why=t("advice.free" if found.get("free") else "advice.low"))
        if found["cost"]:
            later = found["cost"]["later"]
            yield t("advice.cost_now" if later is None else "advice.cost", **found["cost"])

    def learned(self, found):
        """What the learned method says in an incident."""
        if found["warning"]:
            yield self.t("learned.warns_alone" if found["alone"] else "learned.warns_both",
                         time=self.screen.time(found["warning"]["since"]))
            yield self.origin(found["warning"])
        else:
            yield from self.opinion(found["opinion"])

    def suggestion(self, found):
        """The calculated cause of an incident that a person has to confirm, then its reasons."""
        t = self.t
        if found is None:
            yield t("suggestion.none")
            return
        yield t("suggestion.cause", cause=self.resource(found["cause"]), kind=t(f"cause.{found['kind']}"), score=found["score"])
        yield t("suggestion.ranked", place=found["place"], score=found["ranking"]) if found["place"] else t("suggestion.not_ranked")
        for name in ("same", "alike"):
            if found[name]:
                yield t(f"suggestion.{name}", count=len(found[name]), all=found["cases"], numbers=", ".join(few(list(map(str, found[name])))))
        if not found["same"] and not found["alike"]:
            yield t("suggestion.other_cases" if found["cases"] else "suggestion.no_cases", all=found["cases"])
        if found["changed"]:
            yield t("suggestion.changed", time=self.time(found["changed"]))
        if found["failure"]:
            yield t("suggestion.failure", name=t.content(found["failure"]))

    def opinion(self, found):
        """What the learned method says about a resource at present."""
        yield self.t(f"learned.{found['state']}", reason=self.t(f"learned.no_{found['reason']}") if found["reason"] else "")
        yield self.origin(found)

    def origin(self, found):
        return self.t("learned.origin", version=found["version"], runs=found["runs"])

    def time(self, text):
        """Only the time of day when it is the day that the screen is about."""
        moment = self.screen.time(text)
        return moment.time() if moment.date() == self.day else moment

    def duration(self, seconds):
        minutes, seconds = divmod(round(seconds), 60)
        if not minutes:
            return self.t("time.seconds", seconds=seconds)
        return self.t("time.minutes", minutes=minutes) if not seconds else \
            self.t("time.both", minutes=minutes, seconds=seconds)


def simulated_time(t, minutes):
    """How long a scenario takes, in the largest unit that fits."""
    for unit, size in (("days", 1440), ("hours", 60)):
        if minutes % size == 0 and minutes >= size:
            return t(f"scenario.{unit}", count=minutes // size)
    return t("scenario.minutes", count=minutes)


def version_lines(screen, item):
    """How a version of the learned method compares with the rule, and why it may not be used."""
    t, compared = screen.t, item["comparison"]
    yield t("learned.compared", runs=compared["runs"])
    for name in ("learned", "rule"):
        found = compared[name]
        yield t(f"learned.of_{name}", false=found["false"], missed=found["missed"],
                days="–" if found["days"] is None else found["days"])
    yield t("learned.refused", reasons=", ".join(t(f"learned.because_{reason}") for reason in item["refused"])) \
        if item["refused"] else t("learned.passed")


def shown(items):
    """How many items of a list are shown: a long one is shortened to 3, but never by only one item."""
    return 3 if len(items) > 4 else len(items)


def few(texts):
    return [*texts[:shown(texts)], *["…"] * (len(texts) > shown(texts))]


def alike(items, *names):
    """The items to show, in their order. Of many items about one type with the same values, only the first are shown.

    Yields each item with the number of those that are left out after it.
    """
    def group(item):
        return (item["resource"].split(":")[1], *(item[name] for name in names))

    groups, seen = {}, {}
    for item in items:
        groups.setdefault(group(item), []).append(item)
    for item in items:
        mine = groups[group(item)]
        seen[group(item)] = place = seen.get(group(item), 0) + 1
        if place <= shown(mine):
            yield item, len(mine) - place if place == shown(mine) else 0
