"""Commands of the reviews area."""
from pathlib import Path

from ..actions.service import Actions
from ..collection.service import Collection
from ..graph.service import Graph
from ..incidents.service import Incidents
from ..pkg import cli
from ..pkg.errors import Refused, problem
from ..pkg.words import Words, alike, few
from ..signals.service import Signals
from ..simulation.service import Simulation
from .service import FIGURES, Reviews


def add_commands(commands, common, t):
    def command(name, run, number=None):
        added = cli.add_command(commands, common, t, name,
                                lambda options, screen: _with_reviews(run, options, screen))
        if number:
            added.add_argument("number", metavar="NUMBER", type=int, help=t(f"help.{number}"))
        return added

    command("reviews", reviews)
    command("review", review, "incident_number").add_argument("--export", metavar="FILE", type=Path,
                                                               help=t("help.review_export"))
    accepts = command("accept", accept, "record_number")
    command("decline", decline, "record_number").add_argument(
        "--reason", metavar="TEXT", required=True, help=t("help.decline_reason"))
    command("follow-ups", follow_ups)
    changes = command("follow-up", follow_up, "follow_up_number")
    changes.add_argument("--done", action="store_true", help=t("help.follow_up_done"))
    counts, compares = command("figures", figures), command("compare", compare)
    counts.add_argument("periods", metavar="RUNS", nargs="*", help=t("help.figures_periods"))
    counts.add_argument("--show", choices=FIGURES, help=t("help.figures_show"))
    for name in ("one", "other"):
        compares.add_argument(name, metavar="NUMBER", type=int, help=t("help.compare_run"))
    for added in (counts, compares):
        added.add_argument("--export", metavar="FILE", type=Path, help=t("help.figures_export"))
    for added in (accepts, changes):
        added.add_argument("--owner", metavar="NAME", help=t("help.follow_up_owner"))
        added.add_argument("--due", metavar="DATE", help=t("help.follow_up_due"))


def _with_reviews(run, options, screen):
    place = options.db, options.catalogue
    with (Graph(*place) as graph, Signals(*place, graph) as signals, Incidents(*place, graph, signals) as incidents,
          Actions(*place, graph, signals, incidents) as actions,
          Collection(*place, graph, signals) as collection,
          Simulation(*place, graph, signals, incidents, actions, collection) as simulation,
          Reviews(*place, graph, signals, incidents, actions, simulation) as found):
        screen.zone = graph.zone
        run(found, options, screen)


def reviews(area, options, screen):
    found = area.list()
    if screen.as_json:
        screen.data(found)
        return
    words = Words(area.signals, screen)
    for item in found:
        screen.text("review.line", incident=item["incident"], run=item["run"],
                    priority=item["priority"], cause=words.resource(item["cause"]),
                    kind=screen.t(f"cause.{item['kind']}"))
    if not found:
        screen.text("review.none")


def review(area, options, screen):
    found = area.show(options.number)
    _show(options, screen, found, lines(area, screen, found), "review.exported")


def _show(options, screen, found, shown, exported):
    """Writes the lines to a file or shows them. shown: (level, text) of every line."""
    if options.export:
        try:
            with open(options.export, "x", encoding="utf-8", newline="\n") as file:
                file.write(markdown(shown))
        except FileExistsError:
            raise Refused(problem("refused.file_exists", file=str(options.export))) from None
        except OSError:
            raise Refused(problem("refused.no_file", file=str(options.export))) from None
        if not screen.as_json:
            screen.text(exported, file=str(options.export))
            return
    if screen.as_json:
        screen.data(found)
        return
    for level, line in shown:
        screen.line(line, max(0, level - 1))


def markdown(shown):
    """The same lines, with headings and lists."""
    text = []
    for level, line in shown:
        if level < 2:
            text += ["", "#" * (level + 1) + " " + line.rstrip(":："), ""]
        else:
            text.append("- " + line)
    return "\n".join(text).strip() + "\n"


def finding_text(t, finding):
    return t.content(finding["name"]) if finding["name"] else t(f"finding.{finding['found']}")


def lines(area, screen, found):
    """(level, text): 0 for the title, 1 for a heading, 2 for an entry."""
    t, words = screen.t, Words(area.signals, screen)
    words.day = screen.time(found["response"]["start"]).date()
    cause, trigger, response = found["cause"], found["trigger"], found["response"]
    yield 0, t("review.title", incident=found["incident"], run=found["run"])

    yield 1, t("review.summary")
    key = "review.cause_confirmed" if cause["confirmed_by"] else "review.cause_alarm" if cause["kind"] == "alarm" else \
        "review.cause_likely" if cause["sure"] else "review.cause_unconfirmed"
    yield 2, t(key, resource=words.resource(cause["resource"]), kind=t(f"cause.{cause['kind']}"),
               score=cause["score"], person=cause["confirmed_by"])
    if trigger["change"]:
        yield 2, t("review.trigger_found" if cause["sure"] else "review.trigger_unconfirmed",
                   resource=words.resource(trigger["change"]["resource"]), time=words.time(trigger["change"]["at"]),
                   text=t.content(trigger["change"]["text"]))
    else:
        yield 2, t(f"review.trigger_{trigger['state']}")
    if found["finding"]:
        finding = found["finding"]
        yield 2, t("review.finding", found=finding_text(t, finding), person=finding["person"],
                   time=words.time(finding["at"]), note=finding["note"])
    yield 2, t("review.start_known" if response["known"] else "review.start_unknown",
               time=screen.time(response["start"]))
    yield 2, t("review.detected", duration=words.duration(response["detected_s"]))
    if response["recovered_s"] is None:
        yield 2, t("review.not_verified")
    else:
        yield 2, t("review.recovered", duration=words.duration(response["recovered_s"]))

    yield 1, t("review.timeline")
    for item in found["timeline"]:
        yield 2, t("review.entry", time=words.time(item["at"]), text=_entry(t, words, item),
                   record=t(f"review.record_{item['record']}", number=str(item["number"])))

    yield 1, t("review.impact")
    for item, more in alike(found["impact"]["resources"], "seconds"):
        yield 2, t("review.resource", resource=words.resource(item["resource"]),
                   duration=words.duration(item["seconds"]))
        if more:
            yield 2, t("review.more", count=more, duration=words.duration(item["seconds"]))
    for item in found["impact"]["services"]:
        yield 2, t("review.service", service=t.content(item["name"]), duration=words.duration(item["seconds"]),
                   behind=", ".join(few([words.resource(resource) for resource in item["behind"]])))

    # a reference case to keep; the rest is follow-up work: what is proposed or declined, then what was created of it here
    created = {item["record"] for item in found["follow_ups"]}
    for heading, records in (("review.records", [item for item in found["records"] if item["kind"] == "failure_mode"]),
                             ("review.work", [item for item in found["records"] if item["kind"] != "failure_mode" and item["number"] not in created])):
        yield 1, t(heading)
        for item in records:
            yield 2, _record(t, item)
        if not records:
            yield 2, t("review.no_records")

    yield 1, t("review.follow_ups")
    for item in found["follow_ups"]:
        yield 2, _follow_up(t, item)
    if not found["follow_ups"]:
        yield 2, t("review.no_follow_ups")


def _entry(t, words, item):
    values = {name: words.resource(item[name]) for name in ("resource",) if name in item}
    if item["kind"] == "change":
        values["text"] = t.content(item["text"])
    elif item["kind"] == "first_alert":
        values["metric"] = words.metric(item["resource"], item["metric"]) if item["metric"] else t("review.no_metric")
    elif item["kind"] in ("cause", "cause_confirmed"):
        values |= {"kind": t(f"cause.{item['cause']}"), "score": item.get("score"), "person": item.get("person")}
    elif item["kind"] in ("work_order", "work_order_changed"):
        values["reason"] = t(item["reason"][0], **item["reason"][1])
    elif item["kind"] == "action":
        text = t(f"action.did_{item['did']}")
        if item["person"]:
            text = t("action.by", text=text, person=item["person"])
        if item["reason"]:
            text = t("action.because", text=text, reason=t(item["reason"][0], **item["reason"][1]))
        values |= {"number": item["action"], "name": t.content(item["name"]), "text": text}
    elif item["kind"] in ("taken", "escalated", "again", "reported"):
        if "service" in item:
            values |= {"service": words.name(item["service"]), "text": item["text"]}
        return t(f"event.{item['kind']}", person=item["person"], minutes=item.get("minutes"), **values)
    elif item["person"]:
        return t("review.did_closed_by", person=item["person"])
    return t(f"review.did_{item['kind']}", **values)


def _record(t, item):
    text = t("review.record", number=item["number"], kind=t(f"prevention.{item['kind']}"),
             text=t.content(item["text"]), state=t(f"review.record_state_{item['state']}"))
    if item["kind"] == "failure_mode" and not item["confirmed"]:
        text = t("review.record_unconfirmed", text=text)
    if len(item["incidents"]) > 1:
        text = t("review.record_incidents", text=text, incidents=", ".join(map(str, item["incidents"])))
    if item["declined_before"]:
        text = t("review.record_declined_before", text=text, number=item["declined_before"])
    if item["reason"]:
        text = t("action.because", text=text, reason=item["reason"])
    return _came_back(t, text, item, item["number"])


def _came_back(t, text, item, record):
    """Marks work that did not prevent the fault."""
    return t("review.came_back", text=text, incidents=", ".join(map(str, item["came_back"])), number=record) if item["came_back"] else text


def _follow_up(t, item):
    text = t("review.follow_up", number=item["number"], text=t.content(item["text"]),
             owner=item["owner"] or t("review.no_owner"), due=item["due"] or t("review.no_due"),
             state=t("review.follow_up_withdrawn" if item["record_state"] == "declined" else
                     "review.follow_up_overdue" if item["overdue"] else f"review.follow_up_{item['state']}"))
    return _came_back(t, text, item, item["record"])


# --- figures over several runs

def figures(area, options, screen):
    periods = options.periods or [None]
    if len(periods) > 2:
        raise Refused(problem("refused.bad_runs", value=" ".join(periods)))
    found = [area.figures(period) for period in periods]
    shown = _entries(area, screen, found, options.show) if options.show else _figures(screen, found)
    _show(options, screen, {"simulated": True, "periods": found}, shown, "figures.exported")


def _value(screen, name, item):
    """A figure as text."""
    t, value = screen.t, item["value"]
    if value is None:
        return t("figures.not_available")
    if name in ("detect", "recover"):
        return Words(None, screen).duration(value)
    if name in ("cause", "agreement", "actions", "undone"):
        return t("figures.percent", value=round(value * 100))
    return t("figures.days", value=round(value, 1)) if name == "wear" else _number(t, value)


def _number(t, value):
    return t.format(int(value) if value == int(value) else round(value, 1))


def _heading(screen, found):
    t = screen.t
    yield 0, t("figures.title")
    yield 2, t("figures.simulated")
    for item in found:
        if not item["last"]:
            yield 2, t("run.no_runs")
            continue
        yield 2, t("figures.period", first=item["first"], last=item["last"], runs=len(item["runs"]), incidents=item["incidents"])
        for name, count in item["left_out"].items():
            if count:
                yield 2, t(f"figures.left_out_{name}", count=count)


def _figures(screen, found):
    t = screen.t
    yield from _heading(screen, found)
    yield 1, t("figures.heading")
    for name in FIGURES:
        values = []
        for item in found:
            figure = item["figures"][name]
            unit = t("figures.of_actions" if name in ("actions", "undone") else "figures.of_incidents", count=figure["from"])
            values.append(t("figures.value", value=_value(screen, name, figure), unit=unit) if figure["value"] is not None
                          else _value(screen, name, figure))
            if figure["left_out"]:
                values[-1] = t("figures.without", text=values[-1], count=figure["left_out"])
            if figure.get("warn"):
                values[-1] = t("figures.warn", text=values[-1])
        yield 2, t("figures.line", name=t(f"figures.name_{name}"), value=" | ".join(values))
        if any(item["figures"][name].get("warn") for item in found):
            yield 3, t(f"figures.warn_{name}")
    yield 1, t("figures.goals")
    for name in ("detect", "cause", "recover"):
        goals = [item["goals"][name] for item in found]
        text = t(f"figures.goal_{name}", minutes=goals[0].get("minutes"), share=round(goals[0].get("share", 0) * 100))
        yield 2, t("figures.line", name=text, value=" | ".join(t(f"figures.{goal['state']}") for goal in goals))
    words = Words(None, screen)
    for item in found:
        goal = item["goals"]["recover"]
        if goal["from"]:
            yield 2, t("figures.with_and_without", one=words.duration(goal["with_s"]), other=words.duration(goal["without_s"]),
                       count=goal["from"], first=item["first"], last=item["last"])
        for run in goal["missing"]:
            yield 2, t("figures.missing", **run)
    if any(item["goals"]["recover"]["from"] for item in found):
        yield 2, t("figures.assumed")


def _entries(area, screen, found, name):
    """The incidents behind one figure."""
    t, words = screen.t, Words(area.signals, screen)
    yield from _heading(screen, found)
    for period in found:
        figure = period["figures"][name]
        yield 1, t("figures.line", name=t(f"figures.name_{name}"), value=_value(screen, name, figure))
        for item in figure["entries"]:
            if name in ("detect", "recover", "wear"):
                value = words.duration(item["value"]) if name != "wear" else t("figures.days", value=round(item["value"] / 86400, 1))
            elif name in ("actions", "undone"):
                value = t("figures.action", number=item["action"], answer=t("yes" if item["value"] else "no"))
            elif name == "repeats":
                value = t("figures.repeat", number=item["earlier"])
                value = t("figures.prevention", text=value, records=", ".join(map(str, item["records"]))) if item["records"] \
                    else t("figures.no_prevention", text=value)
            else:
                value = t("yes" if item["value"] else "no") if name == "cause" else \
                    t(f"figures.agreement_{item['agreement']}") if name == "agreement" else t.format(item["value"])
            yield 2, t("figures.entry", incident=item["incident"], run=item["run"], value=value)
        if figure["left_out"]:
            yield 2, t("figures.others", count=figure["left_out"])


def compare(area, options, screen):
    found = area.compare(options.one, options.other)
    _show(options, screen, found, _compared(area, screen, found), "figures.exported")


def _compared(area, screen, found):
    t, words, sides = screen.t, Words(area.signals, screen), found["sides"]

    def line(name, value):
        return 2, t("figures.line", name=name, value=" | ".join(value(side) for side in sides))

    def duration(value):
        return t("figures.not_available") if value is None else words.duration(value)

    yield 0, t("figures.compared", one=sides[0]["run"], other=sides[1]["run"], scenario=found["scenario"], seed=found["seed"])
    yield 2, t("figures.simulated")
    yield 1, t("figures.differences")
    for item in found["differences"]:
        name = item["setting"]
        yield 2, t("figures.line", name=t(f"figures.setting_{name}") if name in ("limits", "actions", "mode", "learned") else name,
                   value=" | ".join(_setting(t, name, value) for value in item["values"]))
    yield 1, t("figures.results")
    yield line(t("figures.name_detect"), lambda side: duration(side["detect_s"]))
    yield line(t("figures.alert_count"), lambda side: t.format(side["alerts"]))
    yield line(t("figures.incident_count"), lambda side: t.format(side["incidents"]))
    yield line(t("figures.first_cause"), lambda side: t("figures.not_available") if side["cause"] is None else
               t("figures.cause", cause=words.resource(side["cause"]), score=side["confidence"], result=t(f"figures.result_{side['result']}")))
    yield line(t("figures.name_recover"), lambda side: duration(side["recover_s"]))
    yield line(t("figures.expected"), lambda side: t("yes" if side["right"] else "no"))
    yield 2, t("figures.assumed")


def _setting(t, name, value):
    if name == "limits":
        return t(f"figures.limits_{value}")
    if name == "actions":
        return t("yes" if value else "no")
    if name == "mode":
        return t(f"figures.mode_{value}")
    return "–" if value is None else t.format(value)


def accept(area, options, screen):
    number = area.accept(options.number, options.by, options.owner, options.due)
    if screen.as_json:
        screen.data({"record": options.number, "state": "accepted", "follow_up": number})
    else:
        screen.text("review.accept_saved" if number else "review.case_saved", number=options.number, person=options.by, follow_up=number)


def decline(area, options, screen):
    area.decline(options.number, options.reason, options.by)
    if screen.as_json:
        screen.data({"record": options.number, "state": "declined"})
    else:
        screen.text("review.decline_saved", number=options.number, person=options.by)


def follow_ups(area, options, screen):
    found = area.follow_ups()
    if screen.as_json:
        screen.data(found)
        return
    for item in found:
        screen.line(_follow_up(screen.t, item))
    if not found:
        screen.text("review.no_follow_ups")


def follow_up(area, options, screen):
    area.change_follow_up(options.number, options.by, options.owner, options.due, options.done)
    if screen.as_json:
        screen.data({"follow_up": options.number})
    else:
        screen.text("review.follow_up_saved", number=options.number)
