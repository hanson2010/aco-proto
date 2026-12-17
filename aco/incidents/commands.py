"""Commands of the incidents area."""
from ..graph.service import Graph
from ..pkg import cli
from ..pkg.errors import Refused, problem
from ..pkg.words import Words, alike, few, shown, version_lines
from ..signals.service import Signals
from .service import Incidents

NEXT = 3  # flights that the business view names


def add_commands(commands, common, t):
    def command(name, run):
        return cli.add_command(commands, common, t, name,
                               lambda options, screen: _with_incidents(run, options, screen))

    command("incidents", incidents).add_argument("--run", metavar="NUMBER", type=int, help=t("help.run_number"),
                                                 dest="run_number")
    added = [command("incident", incident), command("confirm-cause", confirm_cause),
             command("close", close), command("take", take)]
    for item in added:
        item.add_argument("number", metavar="NUMBER", type=int, help=t("help.incident_number"))
    added[0].add_argument("--view", choices=("business", "technical"), help=t("help.incident_view"))
    added[2].add_argument("--note", metavar="TEXT", help=t("help.close_note"))
    added[1].add_argument("resource", metavar="RESOURCE", help=t("help.id"))
    for name, run in (("services", services), ("noise", noise), ("supplies", supplies)):
        command(name, run).add_argument("--run", metavar="NUMBER", type=int, help=t("help.run_number"),
                                        dest="run_number")
    added = command("areas", areas)
    added.add_argument("area", metavar="AREA", nargs="?", help=t("help.areas_area"))
    added.add_argument("--run", metavar="NUMBER", type=int, help=t("help.run_number"), dest="run_number")
    added = command("condition", condition)
    added.add_argument("id", metavar="ID", nargs="?", help=t("help.id"))
    added.add_argument("--run", metavar="NUMBER", type=int, help=t("help.run_number"), dest="run_number")
    added = command("learned", learned)
    added.add_argument("--use", metavar="VERSION", type=int, help=t("help.learned_use"))
    added.add_argument("--stop", action="store_true", help=t("help.learned_stop"))
    command("load-failures", load_failures).add_argument("folder", metavar="FOLDER", nargs="?",
                                                         help=t("help.load_failures_folder"))
    command("failures", failures).add_argument("name", metavar="FAILURE", nargs="?", help=t("help.failure_name"))
    added = command("maintenance", maintenance)
    added.add_argument("resources", metavar="RESOURCE", nargs="*", help=t("help.id"))
    added.add_argument("--from", metavar="TIME", dest="since", help=t("help.maintenance_from"))
    added.add_argument("--until", metavar="TIME", help=t("help.maintenance_until"))
    added.add_argument("--note", metavar="TEXT", help=t("help.maintenance_note"))
    added.add_argument("--end", metavar="NUMBER", type=int, help=t("help.maintenance_end"))
    added.add_argument("--postpone", metavar="NUMBER", type=int, help=t("help.maintenance_postpone"))
    added = command("choices", choices)
    added.add_argument("--priority", metavar="P0,P1", help=t("help.choices_priority"))
    added.add_argument("--service", metavar="ID,ID", help=t("help.choices_service"))
    added.add_argument("--system", metavar="NAME,NAME", help=t("help.choices_system"))
    added.add_argument("--view", choices=("business", "technical"), help=t("help.choices_view"))
    added.add_argument("--reset", action="store_true", help=t("help.choices_reset"))


def _with_incidents(run, options, screen):
    with (Graph(options.db, options.catalogue) as graph, Signals(options.db, options.catalogue, graph) as signals,
          Incidents(options.db, options.catalogue, graph, signals) as found):
        screen.zone = graph.zone
        run(found, options, screen)


def incidents(area, options, screen):
    found = area.list(area.signals.run(options.run_number)["number"])
    if screen.as_json:
        screen.data(found)
        return
    words = Words(area.signals, screen)
    for item in sorted(found, key=lambda item: (item["state"] != "open", item["priority"] or "P9", item["number"])):
        if item["state"] == "merged":
            screen.text("incident.merged", number=item["number"], into=item["merged_into"])
            continue
        screen.text("incident.line", number=item["number"], priority=item["priority"] or "–", state=screen.t(f"incident.state_{item['state']}"),
                    opened=screen.time(item["opened"]), alerts=item["alerts"], cause=cause_text(words, item))
    if not found:
        screen.text("incident.none")
    for item in area.crowding.list(area.signals.run(options.run_number)["number"]):
        if item["until"] is None:
            screen.line(crowding_text(words, item))
    for item in area.supplies.list(area.signals.run(options.run_number)["number"]):
        if item["until"] is None:
            screen.line(supply_text(words, item))
    for item in area.peaks(area.signals.run(options.run_number)["number"]):
        screen.line(peak_text(words, item))


def peak_text(words, item):
    """What belongs to one flight peak."""
    t = words.t
    parts = [t("peak.incident", number=number) for number in item["incidents"]]
    parts += [t("peak.area", area=words.name(area)) for area in item["areas"]] + [words.name(circuit) for circuit in item["circuits"]]
    return t("peak.line", since=words.screen.time(item["since"]), parts=", ".join(parts))


def supply_text(words, item):
    time = words.screen.time
    return words.t("supplies.advice" if item["until"] is None else "supplies.earlier", resource=words.name(item["resource"]),
                   expected=time(item["expected"]), highest=item["highest"], since=time(item["since"]),
                   until=item["until"] and time(item["until"]))


def _supply(words, screen, item, indent):
    """Why a circuit may reach its limit, and what people can do."""
    screen.line(supply_text(words, item), indent)
    for load in item["loads"]:
        screen.text("supplies.load", indent + 1, resource=words.resource(load["resource"]), kw=load["kw"])
    for measure in item["measures"]:
        screen.text("areas.measure", indent + 1, text=measure)


def supplies(area, options, screen):
    found = area.supplies.show(area.signals.run(options.run_number)["number"])
    if screen.as_json:
        screen.data(found)
        return
    words = Words(area.signals, screen)
    for item in found:
        screen.text("supplies.title", resource=words.resource(item["resource"]), limit=item["limit_kw"],
                    present=screen.t("areas.unknown") if item["present"] is None else cli.amount(screen.t, item["present"], "%"))
        if item["highest"]:
            screen.text("supplies.forecast", 1, time=screen.time(item["highest"]["at"]), share=item["highest"]["share"])
        else:
            screen.text("supplies.old", 1)
        if item["advice"]:
            _supply(words, screen, item["advice"], 1)
        for row in item["earlier"]:
            screen.line(supply_text(words, row), 1)
    if found:
        screen.text("supplies.source", source=screen.t.content(found[0]["source"]))
    else:
        screen.text("supplies.none")


def crowding_text(words, item):
    time = words.screen.time
    return words.t("areas.advice" if item["until"] is None else "areas.earlier", area=words.name(item["area"]),
                   expected=time(item["expected"]), highest=item["highest"], limit=item["limit"],
                   since=time(item["since"]), until=item["until"] and time(item["until"]))


def areas(area, options, screen):
    found = area.crowding.areas(area.signals.run(options.run_number)["number"], options.area)
    if screen.as_json:
        screen.data(found)
        return
    t, words = screen.t, Words(area.signals, screen)

    def number(value, unit=None):
        return t("areas.unknown") if value is None else t("areas.minutes", minutes=value) if unit else t.format(round(value))

    for item in found:
        screen.text("areas.title" if item["limit"] else "areas.title_no_limit", area=words.name(item["area"]), id=item["area"],
                    people=number(item.get("people")), limit=item["limit"])
        if item["counted"]:
            screen.text("areas.counted", 1, time=screen.time(item["counted"]))
        if "queue" in item:
            screen.text("areas.queue", 1, queue=number(item["queue"]), waiting=number(item.get("waiting_time"), "min"))
        forecast = item["forecast"]
        for value in forecast["values"] if options.area else forecast["values"][-1:]:
            screen.text("areas.forecast", 1, time=screen.time(value["at"]), value=value["value"], low=value["low"],
                        high=value["high"])
        if forecast["state"] != "known":
            screen.text(f"areas.{forecast['state']}", 1)
        elif forecast["assumed"] and options.area:
            screen.text("areas.assumed", 1)
        if item["advice"]:
            screen.line(crowding_text(words, item["advice"]), 1)
        if not options.area:
            continue
        if item["advice"]:
            for measure in item["advice"]["measures"]:
                screen.text("areas.measure", 2, text=measure)
            for number in item["advice"]["overlaps"]:
                screen.text("areas.overlap", 2, number=number)
        flights = item["advice"]["flights"] if item["advice"] else item["flights"]
        if flights:
            screen.text("areas.flights", 1)
        for flight in flights:
            screen.text("areas.flight", 2, flight=words.flight(flight), people=flight["people"])
        for row in item["earlier"]:
            screen.line(crowding_text(words, row), 1)
        if item["accuracy"]:
            screen.text("areas.accuracy", 1, **item["accuracy"])
    if not found:
        screen.text("areas.none")


def cause_text(words, item):
    t = words.t
    if item["confirmed"]:
        return t("incident.cause_confirmed", cause=words.resource(item["confirmed"]["cause"]),
                 kind=t(f"cause.{item['confirmed']['kind']}"))
    return t(f"incident.cause_{item['result']}", cause=words.resource(item["cause"]),
             kind=t(f"cause.{item['cause_kind']}"), score=item["confidence"])


def incident(area, options, screen):
    found = area.show(options.number)
    if found["state"] != "merged":
        found["flights"] = area.flights(options.number)
    if screen.as_json:
        screen.data(found)
        return
    t, words = screen.t, Words(area.signals, screen)
    if found["state"] == "merged":
        screen.text("incident.merged", number=found["number"], into=found["merged_into"])
        return
    words.day = screen.time(found["opened"]).date()
    screen.text("incident.title", number=found["number"], state=t(f"incident.state_{found['state']}"),
                priority=found["priority"] or "–")
    screen.text("incident.opened", 1, time=screen.time(found["opened"]), first=words.time(found["first"]))
    if found["again"]:
        screen.text("incident.again", 1, count=found["again"])
    if found["earlier"]:
        screen.text("incident.earlier", 1, number=found["earlier"])
    if found["taken_by"]:
        screen.text("incident.taken", 1, person=found["taken_by"], time=screen.time(found["taken_at"]))
    elif found["state"] == "open":
        screen.text("incident.not_taken", 1)
    if found["state"] == "open":  # what would refuse closing it now
        for key, values in area.why_not_close(found["number"]):
            screen.text("incident.cannot_close", 1, reason=t(key, **values))
    view = options.view or area.people.person(options.by)["view"]
    if view == "business":
        _why(words, screen, found)
        _business_view(words, screen, found)
        return
    screen.text("incident.window", 1, since=words.time(found["since"]), until=words.time(found["until"]))
    screen.line(cause_text(words, found), 1)
    if found["confirmed"]:
        screen.text("incident.confirmed", 1, person=found["confirmed"]["by"],
                    time=screen.time(found["confirmed"]["at"]))
        if found["confirmed"]["agreement"]:
            screen.text(f"incident.agreement_{found['confirmed']['agreement']}", 2)
    if found["urgent"]:
        screen.text("incident.urgent", 1)
    if found["recovery"]:
        screen.text("incident.recovered", 1, action=recovery_text(t, found["recovery"]),
                    time=screen.time(found["closed_at"]))
    if found["closed_by"]:
        screen.text("incident.closed", 1, person=found["closed_by"], time=screen.time(found["closed_at"]))
        for item in found["events"]:
            if item["kind"] == "closed" and item.get("note"):
                screen.line(item["note"], 2)
    if found["next_check"]:
        check = found["next_check"]
        screen.text(f"incident.next_{check['check']}", 1, resource=words.resource(check["resource"]))
    _trigger(words, screen, found["trigger"])
    for item in found["maintenance"]:
        screen.text("incident.maintenance", 1, number=item["number"], note=item["note"],
                    resources=", ".join(map(words.resource, item["resources"])))
    _why(words, screen, found)
    _around(words, screen, found)
    if found["beside"]:
        screen.text("incident.beside", number=found["beside"])
    if found["peak"]:
        screen.line(peak_text(words, found["peak"]))
        for item in found["peak"]["supplies"]:
            _supply(words, screen, item, 1)
    if found["doubt"]:
        screen.text("incident.doubt", cause=words.resource(found["doubt"]["resource"]), kind=screen.t(f"cause.{found['doubt']['kind']}"),
                    number=found["doubt"]["use"])
    for line in [*(words.learned(found["learned"]) if found["learned"] else ()),
                 *(words.advice(found["advice"]) if found["advice"] else ())]:
        screen.line(line)
    if found["energy"]:
        energy = found["energy"]
        screen.text("cooling.more", since=screen.time(energy["since"]).date(), more=energy["more"])
        for name in ("itself", "weather", "people", "rest"):
            screen.text(f"cooling.more_{name}", 1, value=energy[name])
    screen.text("incident.candidates")
    for place, candidate in enumerate(found["candidates"], 1):
        _candidate(words, screen, area.graph, place, candidate)
    for item in found["ruled_out"][:shown(found["ruled_out"])]:
        readings = ", ".join(t("incident.ruled_out_reading", metric=words.metric(item["resource"], reading["metric"]),
                               value=words.amount(item["resource"], reading["metric"], reading["value"]))
                             for reading in item["readings"])
        screen.text("incident.ruled_out", 1, resource=words.resource(item["resource"]), readings=readings,
                    time=words.time(max(reading["at"] for reading in item["readings"])))
    if len(found["ruled_out"]) > shown(found["ruled_out"]):
        screen.text("incident.ruled_out_more", 1, count=len(found["ruled_out"]) - shown(found["ruled_out"]))
    if found["failure"]:
        _failures(words, screen, found["failure"])
        _same_model(words, screen, found["same_model"])
    if found["finding"]:
        screen.line(finding_text(words, found["finding"]))
    screen.text("incident.alerts", count=len(found["alerts"]))
    for alert, more in alike(found["alerts"], "metric", "kind"):
        _alert(words, screen, alert)
        if more:
            screen.text("alert.more", 1, count=more)
    screen.text("incident.affected")
    for item, more in alike(found["affected"], "state"):
        screen.text("incident.affected_line", 1, resource=words.resource(item["resource"]),
                    state=t(f"state.{item['state']}"))
        if more:
            kind = area.graph.types.resources[item["resource"].split(":")[1]]["name"]
            screen.text("incident.affected_more", 1, type=t.content(kind), state=t(f"state.{item['state']}"),
                        count=more)
    for item in found["failure_modes"]:
        screen.text("incident.failure_mode", number=item["number"], incident=item["incident"],
                    text=t.content(item["text"]))
    _noise(screen, found["noise"])
    done = [item for item in found["events"] if item["kind"] == "action"]
    if done:
        screen.text("incident.actions")
        for item in done:
            screen.line(event_text(words, item), 1)
    if not found["similar"]:
        screen.text("incident.no_similar")
    for item in found["similar"]:
        kind = area.graph.types.resources[item["cause_type"]]["name"]
        screen.text("incident.similar", number=item["number"], run=item["run"], type=t.content(kind),
                    kind=t(f"cause.{item['cause_kind']}"), count=len(item["alerts"]),
                    action=recovery_text(t, item["recovery"]))
        screen.text(f"incident.similar_{item['origin']}", 1)


def _failures(words, screen, match):
    """What may be wrong with the resource, with everything that speaks for and against it."""
    t, resource = words.t, match["resource"]
    screen.text("failure.title", resource=words.resource(resource), time=words.time(match["at"]))
    if not match["fits"]:
        screen.text("failure.unknown", 1)
    for place, item in enumerate(match["fits"], 1):
        screen.text("failure.unconfirmed" if item["missing"] else "failure.line", 1, place=place,
                    name=t.content(item["name"]), fit=item["fit"], version=item["version"])
        _speaks(words, screen, resource, item)
        screen.text("failure.experience" if item["right"] + item["wrong"] else "failure.no_experience", 2,
                    right=item["right"], count=item["right"] + item["wrong"])
        screen.text("failure.source", 2, source=t.content(item["source"]))
    for item in match["ruled_out"]:
        screen.text("failure.ruled_out", 1, name=t.content(item["name"]), version=item["version"])
        _speaks(words, screen, resource, item)


def _same_model(words, screen, same):
    if not same or not same["findings"]:
        screen.text("same_model.none", 1)
        return
    screen.text("same_model.title", 1, model=same["model"])
    for item in same["findings"]:
        screen.text("same_model.line", 2, found=found_text(words.t, item), count=item["count"],
                    resource=words.resource(item["resource"]), time=screen.time(item["at"]), number=item["work_order"])


def _speaks(words, screen, resource, item):
    t = words.t
    for group in ("for", "against"):
        for sign in item[group]:
            text = sign_text(words, resource, sign)
            if "unlike" in sign:
                text = t("failure.would_fit", text=text, name=t.content(sign["unlike_name"]))
            screen.text(f"failure.{group}", 2, text=text)
    for check in item["checks"]:
        screen.text("failure.missing", 2, metric=words.metric(resource, check["metric"]), check=t.content(check["text"]))


def sign_text(words, resource, sign):
    side = "" if sign["state"] == "normal" else "_low" if sign["value"] < sign["normal"] else "_high"
    values = {name: words.amount(resource, sign["metric"], sign[name]) for name in ("value", "normal")
              if sign[name] is not None}
    return words.t(f"sign.{sign['state']}{side}", metric=words.metric(resource, sign["metric"]), **values)


def found_text(t, finding):
    return t.content(finding["name"]) if finding["name"] else t(f"finding.{finding['found']}")


def finding_text(words, finding):
    key = "finding.line" if finding["suggested"] is None else "finding.right" if finding["right"] else "finding.wrong"
    return words.t(key, found=found_text(words.t, finding), person=finding["person"],
                   time=words.screen.time(finding["at"]), note=finding["note"], number=finding["work_order"])


def load_failures(area, options, screen):
    found = area.load_failures(options.by, options.folder)
    if screen.as_json:
        screen.data(found)
        return
    for kind, names in found.items():
        if names:
            screen.text(f"failures.{kind}", names=", ".join(names))


def failures(area, options, screen):
    found = area.failure(options.name) if options.name else area.failures()
    if screen.as_json:
        screen.data(found)
        return
    t = screen.t
    if not options.name:
        for item in found:
            screen.text("failures.line", name=t.content(item["name"]), id=item["failure"], version=item["version"],
                        right=item["right"], wrong=item["wrong"])
        if not found:
            screen.text("failures.none")
        return
    screen.text("failures.title" if found["in_use"] else "failures.not_in_use", name=t.content(found["name"]),
                id=found["failure"], version=found["version"])
    kinds = area.graph.types.resources
    screen.text("failures.types", 1, types=", ".join(t.content(kinds[kind]["name"]) if kind in kinds else kind
                                                     for kind in found["types"]))
    for name in ("part", "function", "failure_text", "mechanism"):
        screen.text(f"failures.{name}", 1, text=t.content(found["texts"][name]))

    def metric(name):
        return t.content(area.signals.metrics.types[found["types"][0]][name]["name"])

    for sign in found["signs"]:
        low = area.signals.metrics.types[found["types"][0]][sign["metric"]]["abnormal"] == "low"
        side = "" if sign["shows"] == "outside" else "_low" if low else "_high"
        screen.text("failures.required" if sign.get("required") else "failures.sign", 1,
                    text=t(f"failures.{sign['shows']}{side}", metric=metric(sign["metric"])))
    for item in found["unlike"]:
        screen.text("failures.unlike", 1, failure=item["failure"], metric=metric(item["metric"]))
    for step in found["steps"]:
        screen.text("failures.step", 1, text=t.content(step))
    screen.text("failures.source", 1, text=t.content(found["source"]))
    for item in found["versions"]:
        screen.text("failures.version", 1, version=item["version"], time=screen.time(item["loaded"]),
                    person=item["person"])
    for item in found["findings"]:
        screen.text("failures.finding", 1, incident=item["incident"], found=found_text(t, item),
                    person=item["person"], note=item["note"])


def _why(words, screen, found):
    if found["why"]:
        screen.text("incident.why")
        for item in found["why"]:
            screen.text(f"priority.{item['rule']}", 1, level=item.get("level", ""), gives=item["gives"],
                        service=words.name(item["service"]) if "service" in item else "")


def _business_view(words, screen, found):
    """What the incident means for the airport. The causes are in the technical view."""
    t = words.t
    screen.text("incident.services" if found["services"] else "incident.no_services")
    for item in found["services"]:
        key = "incident.service" if item["minutes"] is None else "incident.service_minutes"
        screen.text(key, 1, service=t.content(item["name"]), level=item["criticality"], minutes=item["minutes"],
                    state=t(f"incident.service_{item['state']}"))
    _around(words, screen, found)
    _flights(words, screen, found["flights"])
    for advice in dict.fromkeys(t.content(item["advice"]) for item in found["events"] if item.get("advice")):
        screen.text("incident.advice", text=advice)
    if found["peak"]:
        screen.line(peak_text(words, found["peak"]))
        for item in found["peak"]["crowding"]:
            screen.line(crowding_text(words, item), 1)
            for measure in item["measures"]:
                screen.text("areas.measure", 2, text=measure)
    screen.text("incident.progress")
    for item in found["events"]:
        screen.line(event_text(words, item), 1)


def _around(words, screen, found):
    """What runs on reserve power, and what else is abnormal in the area of a fire alarm."""
    for item in found["reserve"]:
        screen.text("incident.reserve" if item["minutes"] is not None else "incident.reserve_unknown",
                    resource=words.resource(item["resource"]), resources=len(item["behind"]), minutes=item["minutes"])
    if found["nearby"]:
        screen.text("incident.nearby")
    for item in found["nearby"]:
        screen.text("incident.nearby_line", 1, resource=words.resource(item["resource"]), time=words.time(item["since"]),
                    metric=words.metric(item["resource"], item["metric"]), incident=item["incident"],
                    value=words.amount(item["resource"], item["metric"], item["value"]))


def _flights(words, screen, found):
    if found["state"] == "none":
        screen.text("incident.no_flights")
        return
    if found["state"] == "old":
        screen.text("flights.old", time=screen.time(found["confirmed"]))
    for effect in ("affected", "at_risk"):
        items = [item for item in found["flights"] if item["effect"] == effect]
        if items:
            screen.text(f"incident.flights_{effect}", count=len(items), passengers=sum(item["passengers"] for item in items))
            now = [item for item in items if item["state"] in ("on_time", "delayed")] or items
            for item in now[:NEXT]:
                screen.line(words.flight(item), 1)
            if len(items) > NEXT:
                screen.text("incident.more_flights", 1, count=len(items) - len(now[:NEXT]))
    if not found["flights"]:
        screen.text("incident.flights_none", time=screen.time(found["until"]))


def event_text(words, item):
    t, values = words.t, {"person": item["person"]}
    if item["kind"] == "priority":
        values |= {"before": item["before"] or "–", "after": item["after"]}
    elif item["kind"] == "escalated":
        values["minutes"] = item["minutes"]
    elif item["kind"] == "reported":
        values |= {"service": words.name(item["service"]), "text": item["text"]}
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
    return t("event.line", time=words.time(item["at"]), text=t(f"event.{key}", **values))


def _noise(screen, found):
    screen.text("noise.line", **{name: found[name] for name in ("received", "combined", "incidents", "messages",
                                                               "people", "escalations")})


def recovery_text(t, recovery):
    return t("incident.recovery", name=t.content(recovery["name"]), number=recovery["action"]) if recovery \
        else t("incident.no_recovery")


def _trigger(words, screen, trigger):
    if trigger["change"]:
        change = trigger["change"]
        screen.text("trigger.found", 1, resource=words.resource(change["resource"]), time=words.time(change["at"]),
                    text=words.t.content(change["text"]))
    else:
        screen.text(f"trigger.{trigger['state']}", 1, sources=", ".join(trigger["sources"]) or "–")


def _candidate(words, screen, graph, place, candidate):
    t = words.t
    screen.text("candidate.line", 1, place=place, resource=words.resource(candidate["resource"]),
                kind=t(f"cause.{candidate['kind']}"), score=candidate["score"])
    for check in candidate["checks"]:
        if check["state"] != "found":
            screen.text(f"candidate.{check['kind']}_{check['state']}", 2, sources=", ".join(check["sources"]) or "–")
    paths = [item for item in candidate["evidence"] if item["kind"] == "path"]
    for item in candidate["evidence"]:
        if item not in paths[shown(paths):]:
            _evidence(words, screen, graph, item)
    if len(paths) > shown(paths):
        screen.text("candidate.more_paths", 2, count=len(paths) - shown(paths))
    if "against" not in candidate:  # analysed before evidence against was kept
        return
    for item in candidate["against"]:
        if item["kind"] == "later":
            screen.text("candidate.later", 2, resource=words.resource(item["resource"]), time=words.time(item["at"]))
        else:
            names, more = ", ".join(map(words.resource, item["resources"])), item["count"] - len(item["resources"])
            if more:
                screen.text("candidate.unexplained_more", 2, resources=names, count=more)
            else:
                screen.text("candidate.unexplained", 2, resources=names)
    if not candidate["against"]:
        screen.text("candidate.nothing_against", 2)


def _evidence(words, screen, graph, item):
    t, kind = words.t, item["kind"]
    if kind == "reading":
        key = "candidate.demand" if item["demand"] else "candidate.reading"
        screen.text(key, 2, resource=item["resource"], metric=words.metric(item["resource"], item["metric"]),
                    value=words.amount(item["resource"], item["metric"], item["value"]),
                    time=words.time(item["at"]))
    elif kind == "path":
        steps = [t("query.step", id=step["id"],
                   relation=t.content(graph.types.relations[step["relation"]]["name"]))
                 for step in item["steps"]]
        screen.text("candidate.path", 2, path=" → ".join([item["start"], *steps]))
    elif kind in ("log", "change"):
        screen.text(f"candidate.{kind}", 2, text=t.content(item["text"]), time=words.time(item["at"]))
    elif kind == "trace":
        screen.text("candidate.trace", 2, duration=cli.amount(t, item["duration_ms"], "ms"), time=words.time(item["at"]))


def _alert(words, screen, alert):
    t, resource, metric = words.t, alert["resource"], alert["metric"]
    values = {"time": words.time(alert["started"]), "resource": words.resource(resource)}
    if metric:
        values["metric"] = words.metric(resource, metric)
    if alert["value"] is not None:
        values.update(value=words.amount(resource, metric, alert["value"]),
                      range=t("range.both" if alert["low"] is not None and alert["high"] is not None else
                              "range.high" if alert["high"] is not None else "range.low",
                              low=words.amount(resource, metric, alert["low"] or 0),
                              high=words.amount(resource, metric, alert["high"] or 0)))
    key = "alert.silent" if alert["kind"] == "missing" and not metric else f"alert.{alert['kind']}"
    known = words.signals.known[resource].get(metric)
    if alert["kind"] == "over_limit" and known and known.fixed:
        key = "alert.fixed_limit"  # usual values play no part
    end = t(f"alert.{alert['ended_by']}" if alert["ended_by"] else "alert.ended", time=words.time(alert["ended"])) \
        if alert["ended"] else t("alert.active")
    screen.text("alert.line", 1, text=t(key, **values), end=end)
    for item in alert.get("declining", ()):
        screen.text("alert.worse", 2, metric=words.metric(resource, item["metric"]),
                    **{name: words.amount(resource, item["metric"], item[name]) for name in ("value", "normal", "limit")})
    if alert["count"] > 1:
        screen.text("alert.repeated", 2, count=alert["count"], latest=words.time(alert["latest"]))
    if alert["unstable"]:
        screen.text("alert.unstable", 2)
    if alert["behind"]:
        screen.text("alert.behind", 2, count=len(alert["behind"]), resources=", ".join(few(alert["behind"])))


def confirm_cause(area, options, screen):
    area.confirm_cause(options.number, options.resource, options.by)
    if screen.as_json:
        screen.data({"incident": options.number, "cause": options.resource})
    else:
        screen.text("incident.cause_saved", number=options.number, person=options.by,
                    cause=Words(area.signals, screen).resource(options.resource))


def take(area, options, screen):
    area.take(options.number, options.by)
    if screen.as_json:
        screen.data({"incident": options.number, "taken_by": options.by})
    else:
        screen.text("incident.take_saved", number=options.number, person=options.by)


def services(area, options, screen):
    run = area.signals.run(options.run_number)["number"]
    found = area.services(run)
    if screen.as_json:
        screen.data(found)
        return
    t = screen.t
    for item in found:
        screen.text("services.title", service=t.content(item["name"]), target=item["target"],
                    start=screen.time(item["period_start"]).date(), end=screen.time(item["period_end"]).date())
        if "share" in item:
            screen.text("services.no_share" if item["share"] is None else "services.share", 1, share=item["share"])
        else:
            screen.text("services.minutes", 1, **{name: item[name] for name in ("allowance", "used", "used_before",
                                                                              "remaining", "unknown", "measured")})
        if item["missed"]:
            screen.text("services.missed", 1)
        if item["runs_out"]:
            screen.text("services.runs_out", 1, date=screen.time(item["runs_out"]).date())
        if item["incidents"]:
            screen.text("services.incidents", 1, incidents=", ".join(map(str, item["incidents"])))
    if not found:
        screen.text("services.none")


def noise(area, options, screen):
    found = area.noise(area.signals.run(options.run_number)["number"])
    if screen.as_json:
        screen.data(found)
        return
    _noise(screen, found)
    if found["maintenance"]:
        screen.text("noise.maintenance", count=found["maintenance"])


def condition(area, options, screen):
    found = area.condition(area.signals.run(options.run_number)["number"], options.id)
    if screen.as_json:
        screen.data(found)
        return
    words = Words(area.signals, screen)
    for item in found:
        _condition(words, screen, item, options.id)
    if not found:
        screen.text("condition.none")


def _condition(words, screen, item, alone):
    t, resource = words.t, item["resource"]
    screen.text("condition.unknown" if item["reason"] else "condition.line", resource=words.resource(resource),
                value=item["value"], reason=t(f"condition.{item['reason']}") if item["reason"] else "")
    left = item["left"]
    if left:
        screen.line(words.left(resource, left), 1)
    if not alone:
        return
    for part in item["parts"]:
        name = words.metric(resource, part["metric"])
        if part["reason"]:
            screen.text("condition.part_unknown", 1, metric=name, reason=t(f"condition.{part['reason']}"))
        else:
            screen.text("condition.part", 1, metric=name, share=part["share"],
                        **{key: words.amount(resource, part["metric"], part[key]) for key in ("value", "normal", "limit")})
    if not left:
        screen.text("condition.no_estimate", 1, reason=t(f"condition.why_{item['no_estimate']}"))
    for line in [*(words.opinion(item["learned"]) if item["learned"] else ()),
                 *(words.advice(item["advice"]) if item["advice"] else ())]:
        screen.line(line, 1)
    for one in item["replaced"]:
        screen.text("condition.replaced", 1, part=one["part"], time=screen.time(one["at"]), number=one["work_order"])


def learned(area, options, screen):
    if options.use is not None or options.stop:
        area.use_version(None if options.stop else options.use, options.by)
    found = area.learned.list()
    if screen.as_json:
        screen.data(found)
        return
    for item in found["versions"]:
        screen.text("learned.line_used" if item["in_use"] else "learned.line", number=item["number"],
                    time=screen.time(item["made"]), person=item["person"], runs=item["runs"], models=", ".join(item["models"]))
        for line in version_lines(screen, item):
            screen.line(line, 1)
    for item in found["uses"]:
        screen.text("learned.used" if item["version"] else "learned.stopped", number=item["version"], person=item["person"],
                    time=screen.time(item["at"]))
    if found["versions"]:
        screen.text("learned.source", source=screen.t.content(found["source"]))
    else:
        screen.text("learned.none")


def maintenance(area, options, screen):
    if options.end is not None:
        area.end_maintenance(options.end, options.by)
    elif options.postpone is not None:
        area.postpone_maintenance(options.postpone, options.by)
    elif options.resources:
        since, until = (cli.moment(text, screen.zone) for text in (options.since, options.until))
        if since is None or until is None:
            raise Refused(problem("refused.bad_span"))
        area.announce(options.resources, since, until, options.note, options.by)
    found = area.maintenance()
    if screen.as_json:
        screen.data(found)
        return
    words = Words(area.signals, screen)
    for item in found:
        screen.text("maintenance.ended" if item["ended_by"] else "maintenance.line", number=item["number"],
                    resources=", ".join(map(words.resource, item["resources"])), since=screen.time(item["since"]),
                    until=screen.time(item["until"]), note=item["note"], person=item["ended_by"] or item["person"])
        if item["waits_for"]:
            screen.text("maintenance.waits", 1, person=item["postponed_by"], area=words.name(item["waits_for"]))
        elif item["planned"]:
            screen.text("maintenance.postponed", 1, person=item["postponed_by"], since=screen.time(item["planned"][0]),
                        until=screen.time(item["planned"][1]))
    if not found:
        screen.text("maintenance.none")


def choices(area, options, screen):
    def several(text):
        return None if text is None else [item.strip() for item in text.split(",") if item.strip()]

    given = [several(text) for text in (options.priority, options.service, options.system)]
    if options.reset:
        area.people.reset(options.by)
    if any(item is not None for item in given):
        area.choose(options.by, *given)
    if options.view:
        area.people.set_own(options.by, view=options.view)
    found = area.people.person(options.by)
    if screen.as_json:
        screen.data(found)
        return
    t, choice = screen.t, found["choice"]
    screen.text("choices.title", name=found["name"], role=t(f"people.role_{found['role']}"))
    screen.text("choices.priorities", 1, priorities=", ".join(choice["priorities"]) or t("choices.no_one"))
    if choice["priorities"]:
        screen.text("choices.services", 1, services=", ".join(choice["services"]) or t("choices.all"))
        screen.text("choices.systems", 1, systems=", ".join(choice["systems"]) or t("choices.all"))
    screen.text("choices.view", 1, view=t(f"choices.view_{found['view']}"))


def close(area, options, screen):
    area.close(options.number, options.by, options.note)
    if screen.as_json:
        screen.data({"incident": options.number, "state": "closed"})
    else:
        screen.text("incident.close_saved", number=options.number, person=options.by)
