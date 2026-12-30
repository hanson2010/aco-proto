"""Commands of the actions area."""
from ..graph.service import Graph
from ..incidents.service import Incidents
from ..pkg import cli
from ..pkg.errors import Refused, problem
from ..pkg.words import Words
from ..signals.service import Signals
from .service import Actions, state_key


def add_commands(commands, common, t):
    def command(name, run, number=None):
        added = cli.add_command(commands, common, t, name,
                                lambda options, screen: _with_actions(run, options, screen))
        if number:
            added.add_argument("number", metavar="NUMBER", type=int, help=t(f"help.{number}"))
        return added

    added = command("mode", mode)
    added.add_argument("mode", nargs="?", choices=("act", "advice"), help=t("help.mode_value"))
    for name, run in (("actions", actions), ("work-orders", work_orders)):
        command(name, run).add_argument("--run", metavar="NUMBER", type=int, help=t("help.run_number"),
                                        dest="run_number")
    command("action", action, "action_number")
    command("approve", approve, "action_number")
    command("reject", reject, "action_number").add_argument(
        "--reason", metavar="TEXT", required=True, help=t("help.reject_reason"))
    added = command("clear", clear)
    added.add_argument("resource", metavar="RESOURCE", help=t("help.id"))
    added.add_argument("--note", metavar="TEXT", help=t("help.clear_note"))
    added = command("request", request, "incident_number")
    added.add_argument("runbook", metavar="RUNBOOK", help=t("help.request_runbook"))
    added = command("runbooks", runbooks)
    added.add_argument("name", metavar="NAME", nargs="?", help=t("help.runbook_name"))
    added.add_argument("--remove", action="store_true", help=t("help.runbook_remove"))
    added = command("report", report)
    added.add_argument("service", metavar="SERVICE", help=t("help.report_service"))
    added.add_argument("--text", metavar="TEXT", required=True, help=t("help.report_text"))
    for name, run in (("alarms", alarms), ("inspections", inspections)):
        command(name, run).add_argument("--run", metavar="NUMBER", type=int, help=t("help.run_number"), dest="run_number")
    added = command("alarm-over", alarm_over)
    added.add_argument("area", metavar="AREA", help=t("help.alarm_area"))
    added.add_argument("--note", metavar="TEXT", help=t("help.clear_note"))
    added = command("inspected", inspected)
    added.add_argument("resource", metavar="RESOURCE", help=t("help.id"))
    added.add_argument("--note", metavar="TEXT", help=t("help.inspected_note"))
    added = command("cooling", cooling)
    added.add_argument("--results", action="store_true", help=t("help.cooling_results"))
    added.add_argument("--run", metavar="NUMBER", type=int, help=t("help.run_number"), dest="run_number")
    command("work-order", work_order, "work_order_number")
    added = command("finish", finish, "work_order_number")
    added.add_argument("--note", metavar="TEXT", help=t("help.finish_note"))
    added.add_argument("--found", metavar="FAILURE", help=t("help.finish_found"))
    added.add_argument("--replaced", metavar="PART", help=t("help.finish_replaced"))
    added.add_argument("--cause", metavar="RESULT", help=t("help.finish_cause"))
    added.add_argument("--keep-open", action="store_true", help=t("help.finish_keep_open"))
    command("check-cause", check_cause, "incident_number").add_argument("resource", metavar="RESOURCE", nargs="?",
                                                                        help=t("help.check_cause_resource"))


def _with_actions(run, options, screen):
    with (Graph(options.db, options.catalogue) as graph, Signals(options.db, options.catalogue, graph) as signals,
          Incidents(options.db, options.catalogue, graph, signals) as incidents,
          Actions(options.db, options.catalogue, graph, signals, incidents) as found):
        screen.zone = graph.zone
        run(found, options, screen)


def mode(area, options, screen):
    if options.mode:
        area.set_mode(options.mode, options.by)
    found = area.mode()
    if screen.as_json:
        screen.data(found)
        return
    screen.text(f"mode.{found['mode']}")
    if found["person"]:
        screen.text("mode.set", 1, person=found["person"], time=screen.time(found["recorded"]))


def actions(area, options, screen):
    found = area.list(area.signals.run(options.run_number)["number"])
    if screen.as_json:
        screen.data(found)
        return
    for item in found:
        screen.text("action.line" if item["incident"] else "action.line_alone", number=item["number"],
                    name=screen.t.content(item["name"]), tier=item["tier"], incident=item["incident"], state=screen.t(state_key(item)))
    if not found:
        screen.text("action.none")


def action(area, options, screen):
    found = area.show(options.number)
    if screen.as_json:
        screen.data(found)
        return
    t, words = screen.t, Words(area.signals, screen)
    words.day = screen.time(found["at"]).date()
    screen.text("action.title", number=found["number"], name=t.content(found["name"]), state=t(state_key(found)))
    if found["incident"]:
        screen.text("action.incident", 1, incident=found["incident"], cause=words.resource(found["cause"]),
                    kind=t(f"cause.{found['kind']}"))
    else:
        _setting(words, screen, found["setting"])
    screen.text(f"action.tier_{found['tier']}", 1)
    screen.text("action.targets", 1, targets=", ".join(words.resource(target) for target in found["targets"]))
    _list(screen, "action.steps", found["steps"])
    if found.get("line"):
        _line(words, screen, found["line"])
    if found["undo"]:
        _list(screen, "action.undo_steps" if found["incident"] else "cooling.undo_steps", found["undo_steps"])
    elif found["do"]:
        screen.text("action.no_undo", 1)
    if found["do"] and not found["incident"]:
        screen.text("cooling.check", 1, check=words.duration(found["check_s"]))
    elif found["do"]:
        screen.text("action.check", 1, wait=words.duration(found["wait_s"]), check=words.duration(found["check_s"]))
    if found["incident"]:
        _list(screen, "action.services", found["services"].values(), none="action.no_services")
        screen.text("action.affected", 1, count=len(found["affected"]))
    if found["risk"]:
        _risk(words, screen, found)
    if found["rehearsal"] and found["incident"]:
        good = "good" if found["rehearsal"]["recovered"] else "bad"
        if "goals" in found["rehearsal"]:
            screen.text(f"action.rehearsal_goals_{good}", 1)
            _goals(words, screen, found["rehearsal"]["goals"])
        else:
            screen.text(f"action.rehearsal_{good}", 1, **_counts(found["rehearsal"]))
    for resource in found["blocked"]:
        screen.text("action.blocked", 1, resource=words.resource(resource))
    screen.text("action.records")
    for record in found["records"]:
        screen.text("action.record", 1, time=words.time(record["at"]), text=record_text(t, record, bool(found["incident"])))
        if record["result"] and "area" in record["result"]:
            screen.line(_left_range(words, record["result"]), 2)
        elif record["result"] and "comfort" in record["result"]:
            _saved_energy(screen, record["result"], 2)
        if record["kind"] in ("verified", "check_failed") and "goals" in (record["result"] or {}):
            _goals(words, screen, record["result"]["goals"])


def _setting(words, screen, found):
    """What a cooling proposal is for and what it is expected to bring."""
    screen.text(f"cooling.for_{found['purpose']}", 1, before=found["from"], after=found["to"], saving=round(100 * found["saving"], 1),
                energy=found["energy_kw"], new=found["new_energy_kw"])
    for item in found["areas"]:
        screen.text("cooling.expected", 2, area=words.name(item["area"]), **{name: item[name] for name in (
            "people", "temperature", "humidity", "co2")})


def _saved_energy(screen, result, level):
    if result["comfort"] is not None:
        screen.text("cooling.comfort_kept", level, share=round(100 * result["comfort"]))
    if result["saving"] is None:
        screen.text("cooling.too_few", level)
        return
    screen.text("cooling.saved" if result["clear"] else "cooling.not_clear", level, used=result["used_kwh"],
                expected=result["expected_kwh"], saving=round(100 * result["saving"], 1), error=round(100 * result["error"], 1))


def _left_range(words, result):
    low, high = result["range"]
    return words.t("cooling.left_range", area=words.name(result["area"]), name=words.t(f"cooling.{result['metric']}"),
                   value=result["value"], low=low, high=high)


def cooling(area, options, screen):
    run, t, words = area.signals.run(options.run_number)["number"], screen.t, Words(area.signals, screen)
    found = area.cooling.results(run) if options.results else area.cooling.view(run)
    if screen.as_json:
        screen.data(found)
    elif options.results:
        for item in found:
            screen.text("cooling.change", number=item["number"], time=screen.time(item["at"]), before=item["from"],
                        after=item["to"], state=t(state_key({**item, "incident": None})))
            if item["result"] and "comfort" in item["result"]:
                _saved_energy(screen, item["result"], 1)
            elif item["result"]:
                screen.line(_left_range(words, item["result"]), 1)
        if not found:
            screen.text("cooling.no_changes")
    elif found:
        _plant(words, screen, found)
    else:
        screen.text("cooling.none")


def _plant(words, screen, found):
    t = words.t

    def number(value, unit):
        return t("supplies.unknown") if value is None else cli.amount(t, round(value, 1), unit)

    screen.text("cooling.title", setting=number(found["setting"], "°C"), low=found["low"], high=found["high"],
                outside=number(found["outside"], "°C"), energy=number(found["energy_kw"], "kW"))
    for item in found["areas"]:
        screen.text("cooling.area", 1, area=words.name(item["area"]),
                    people=t("supplies.unknown") if item["people"] is None else round(item["people"]),
                    temperature=number(item["temperature"], "°C"), humidity=number(item["humidity"], "%"),
                    co2=number(item["co2"], "ppm"))
        if item["outside"]:
            screen.text("cooling.outside" if item["occupied"] else "cooling.outside_empty", 2,
                        names=", ".join(t(f"cooling.{name}") for name in item["outside"]))
    for waiting in found["waiting"]:
        screen.text("cooling.waiting", number=waiting)
    if found["reason"]:
        screen.text(f"cooling.why_{found['reason']}")
    elif not found["waiting"]:
        screen.text("cooling.advice" if found["mode"] == "advice" else "cooling.next")
        _setting(words, screen, found["proposal"])
    screen.text("cooling.source", source=t.content(found["source"]))


def _line(words, screen, line):
    """What the change of a line means for the baggage."""
    if line["loses"]:
        screen.text("line.loses", 1, resources=", ".join(map(words.name, line["loses"])))
    if line["delayed"] is not None:
        screen.text("line.delayed", 1, count=line["delayed"], time=words.duration(line["delay_s"]))
    if line["alone"]:
        screen.text("line.alone", 1, resources=", ".join(map(words.name, line["alone"])))


def _goals(words, screen, goals):
    for goal in goals:
        resource, metric = goal["resource"], goal["metric"]
        values = {name: "–" if goal[name] is None else words.amount(resource, metric, goal[name])
                  for name in ("value", "needed")}
        screen.text(f"goal.{goal['how']}", 2, metric=words.metric(resource, metric),
                    of=screen.t(f"goal.of_{goal['of']}"), met=screen.t("goal.met" if goal["met"] else "goal.missed"),
                    **values)


def _risk(words, screen, found):
    """The risk with the value of every factor, what waiting means, and who has to approve."""
    t, risk = words.t, found["risk"]
    factors, waiting = risk["factors"], risk["waiting"]
    screen.text(f"risk.{risk['level']}", 1)
    screen.text("risk.criticality", 2, level=factors["criticality"])
    if factors["interrupts"]:
        screen.text("risk.interrupts", 2, services=", ".join(map(words.name, factors["interrupts"])),
                    level=factors["service_level"])
    else:
        screen.text("risk.no_interrupts", 2)
    screen.text(f"risk.load_{factors['load']}", 2)
    screen.text("risk.undo" if factors["undo"] else "risk.no_undo", 2)
    if found["incident"]:
        screen.text("risk.confirmed" if factors["confirmed"] else "risk.score", 2, score=factors["score"])
    if risk["raised"]:
        screen.text("risk.raised", 2)
    if factors.get("fire_unknown"):
        screen.text("risk.fire_unknown", 2, area=words.name(factors["fire_unknown"]))
    if not found["incident"]:
        screen.text("cooling.waits", 1)
    elif waiting["failing"]:
        screen.text("risk.waiting_fails", 1, services=", ".join(map(words.name, waiting["failing"])))
        if waiting["remaining"] is not None:
            screen.text("risk.waiting_left", 2, minutes=waiting["remaining"])
    elif waiting["later"]:
        screen.text("risk.waiting_later", 1, time=screen.time(waiting["later"]),
                    load=t(f"risk.load_name_{waiting['load']}"))
    else:
        screen.text("risk.waiting_none", 1)
    if found["approvals_needed"]:
        screen.text("action.approvals", 1, count=found["approvals_needed"],
                    people=", ".join(found["approvals"]) or t("risk.nobody"))
        if found["approvers"] < found["approvals_needed"]:
            screen.text("action.few_approvers", 1, count=found["approvers"])


def _counts(result):
    return {"readings": result["readings"], "wrong": result["outside"] + result["missing"]}


def record_text(t, record, incident=True):
    own = not incident and record["kind"] in ("rehearsed", "verified", "check_failed", "expired")
    text = t(f"{'cooling' if own else 'action'}.did_{record['kind']}")
    if record["person"]:
        text = t("action.by", text=text, person=record["person"])
    if record["reason"]:
        key, values = record["reason"]
        text = t("action.because", text=text, reason=t(key, **values))
    if record["kind"] == "risk_risen":
        text = t("action.because", text=text, reason=t(f"risk.{record['risk']}"))
    if record["result"] and record["kind"] in ("verified", "check_failed") and "readings" in record["result"]:
        text = t("action.because", text=text, reason=t("action.counts", **_counts(record["result"])))
    return text


def _list(screen, title, texts, none=None):
    texts = list(texts)
    if not texts and none:
        screen.text(none, 1)
        return
    screen.text(title, 1)
    for text in texts:
        screen.line(screen.t.content(text), 2)


def _saved(screen, key, data, **values):
    if screen.as_json:
        screen.data(data)
    else:
        screen.text(key, **values)


def approve(area, options, screen):
    missing = area.approve(options.number, options.by)
    _saved(screen, "action.approve_once_saved" if missing else "action.approve_saved",
           {"action": options.number, "state": "approved_once" if missing else "approved"}, number=options.number,
           person=options.by)


def reject(area, options, screen):
    area.reject(options.number, options.reason, options.by)
    _saved(screen, "action.reject_saved", {"action": options.number, "state": "rejected"}, number=options.number,
           person=options.by)


def clear(area, options, screen):
    area.clear(options.resource, options.note, options.by)
    _saved(screen, "action.clear_saved", {"resource": options.resource, "state": "cleared"},
           resource=options.resource, person=options.by)


def alarms(area, options, screen):
    found = area.alarms(area.signals.run(options.run_number)["number"])
    if screen.as_json:
        screen.data(found)
        return
    words = Words(area.signals, screen)
    for item in found:
        state = "waiting" if item["blocked"] and item["state"] != "alarm" else item["state"]
        screen.text(f"alarms.{state}", area=words.resource(item["area"]),
                    time=screen.time(item["since"]) if item["since"] else "–")
        if item["over"]:
            screen.text("alarms.over", 1, time=screen.time(item["over"]["at"]), person=item["over"]["person"],
                        note=item["over"]["note"])
    if not found:
        screen.text("alarms.none")


def alarm_over(area, options, screen):
    area.alarm_over(options.area, options.note, options.by)
    _saved(screen, "alarms.over_saved", {"area": options.area, "state": "over"}, area=options.area, person=options.by)


def inspections(area, options, screen):
    found = area.inspections(area.signals.run(options.run_number)["number"])
    if screen.as_json:
        screen.data(found)
        return
    words = Words(area.signals, screen)
    for item in found:
        screen.text(f"inspections.{item['state']}", resource=words.resource(item["resource"]),
                    since=screen.time(item["since"]), until=screen.time(item["until"]))
        if item["last"]:
            screen.text("inspections.last", 1, time=screen.time(item["last"]["at"]), person=item["last"]["person"],
                        note=item["last"]["note"])
        if item["missed"]:
            since, until = map(screen.time, item["missed"][-1])
            screen.text("inspections.missed", 1, count=len(item["missed"]), since=since, until=until)
    screen.text("inspections.assumed" if found else "inspections.none")


def inspected(area, options, screen):
    area.inspected(options.resource, options.note, options.by)
    _saved(screen, "inspections.saved", {"resource": options.resource, "person": options.by}, resource=options.resource,
           person=options.by)


def runbooks(area, options, screen):
    """All of them, or one with its steps. As JSON, one comes as a file of the catalogue holds it."""
    if options.remove:
        area.remove_runbook(options.name, options.by)
        _saved(screen, "runbook.removed", {"runbook": options.name, "state": "removed"}, name=options.name)
        return
    if options.name and options.name not in area.runbooks.found:
        raise Refused(problem("refused.unknown_runbook", name=options.name))
    if screen.as_json:
        screen.data(area.runbooks.found[options.name] if options.name else area.runbooks.found)
        return
    t = screen.t
    for item in area.shown_runbooks(t):
        if options.name in (None, item["id"]):
            screen.text("runbook.line", id=item["id"], name=item["name"], tier=item["tier"])
        if options.name == item["id"]:
            for part in ("steps", "undo_steps", "repair"):
                if item[part]:
                    screen.text(f"runbook.{part}", 1)
                    for step in item[part]:
                        screen.text("runbook.step", 2, text=step)
            if item["accepted"]:
                screen.text("runbook.accepted", 1, person=item["accepted"]["person"], time=screen.time(item["accepted"]["at"]))


def request(area, options, screen):
    area.request(options.number, options.runbook, options.by)
    _saved(screen, "action.request_saved", {"incident": options.number, "runbook": options.runbook},
           name=screen.t.content(area.runbooks.found[options.runbook]["name"]), incident=options.number)


def report(area, options, screen):
    found = area.report(options.service, options.text, options.by)
    if screen.as_json:
        screen.data(found)
    elif found["incident"]:
        screen.text("event.report_incident", number=found["incident"])
    else:
        screen.text("event.report_order", number=found["work_order"])


def reason_text(t, reason):
    key, values = reason
    return t(key, **values)


def work_orders(area, options, screen):
    found = area.work_orders(area.signals.run(options.run_number)["number"])
    if screen.as_json:
        screen.data(found)
        return
    for item in found:
        screen.text("work_order.line", number=item["number"], state=order_state(screen.t, item),
                    team=screen.t.content(item["team"]), due=screen.time(item["due"]),
                    reason=reason_text(screen.t, item["reason"]))
    if not found:
        screen.text("work_order.none")


def order_state(t, item):
    return t("work_order.state_overdue" if item["overdue"] else f"work_order.state_{item['state']}")


def work_order(area, options, screen):
    item = area.work_order(options.number)
    if screen.as_json:
        screen.data(item)
        return
    t, words = screen.t, Words(area.signals, screen)
    screen.text("work_order.title", number=item["number"], state=order_state(t, item))
    if item["incident"]:
        screen.text("work_order.incident", 1, incident=item["incident"])
    screen.text("work_order.reason", 1, reason=reason_text(t, item["reason"]))
    if len(item["changes"]) > 1:
        screen.text("work_order.changes", 1)
        for one in item["changes"]:
            screen.text("work_order.change", 2, time=screen.time(one["at"]), reason=reason_text(t, one["reason"]))
    screen.text("work_order.resource", 1, resource=words.resource(item["resource"]))
    screen.text("work_order.team", 1, team=t.content(item["team"]))
    screen.text("work_order.due", 1, time=screen.time(item["due"]))
    if item["check"]:
        screen.text(f"work_order.check_{item['check']['result'] or 'open'}", 1,
                    resource=words.resource(item["check"]["cause"] or item["check"]["resource"]))
    if item["left"]:
        screen.line(words.left(item["resource"], item["left"]), 1)
    if item["advice"]:
        for line in words.advice(item["advice"]):
            screen.line(line, 1)
    quiet = item["quiet"]
    if quiet and not (item["advice"] and item["advice"]["do"] == "repair"):  # such advice names the time itself
        if quiet.get("until"):
            screen.text("work_order.no_flights", 1, time=screen.time(quiet["at"]), until=screen.time(quiet["until"]))
        elif quiet["at"]:
            screen.text("work_order.quiet", 1, time=screen.time(quiet["at"]))
        else:
            screen.text("work_order.no_quiet", 1)
    if item["steps"]:
        _list(screen, "work_order.steps", item["steps"])
    if item["next_check"]:
        check = item["next_check"]
        screen.text(f"incident.next_{check['check']}", 1, resource=words.resource(check["resource"]))
    if item["failure"]:
        _failure(screen, item["failure"], item["state"] == "open")
    if item["state"] == "closed":
        screen.text("work_order.closed", 1, person=item["closed_by"], time=screen.time(item["closed_at"]),
                    note=item["note"])
        if item["finding"]:
            name = item["finding"]["name"]
            screen.text("work_order.found", 1, found=t.content(name) if name else t(f"finding.{item['finding']['found']}"))
        if item["replaced"]:
            screen.text("work_order.replaced", 1, part=item["replaced"])


def _failure(screen, failure, is_open):
    t = screen.t
    screen.text("work_order.failure", 1, name=t.content(failure["name"]), part=t.content(failure["part"]))
    for step in failure["steps"]:
        screen.line("- " + t.content(step), 2)
    for check in failure["checks"]:
        screen.text("work_order.check", 2, check=t.content(check["text"]))
    if is_open:
        screen.text("work_order.ask", 1)


def check_cause(area, options, screen):
    order = area.work_order(area.check_cause(options.number, options.by, options.resource))
    _saved(screen, "work_order.check_saved", {"incident": options.number, "work_order": order["number"], "resource": order["resource"]},
           number=order["number"], person=options.by, time=screen.time(order["due"]),
           resource=Words(area.signals, screen).resource(order["resource"]))


def finish(area, options, screen):
    state = area.finish_order(options.number, options.note, options.by, options.replaced, options.found, options.cause, options.keep_open)
    _saved(screen, "work_order.finish_saved" if state == "closed" else "work_order.finish_open", {"work_order": options.number, "state": state},
           number=options.number, person=options.by)
