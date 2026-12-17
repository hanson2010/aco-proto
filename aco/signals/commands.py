"""Commands of the signals area."""
import json
from pathlib import Path

from ..graph.service import Graph
from ..pkg import cli, times
from ..pkg.errors import Refused, problem
from ..pkg.words import Words
from .service import Signals

SHOWN = 10  # the newest entries of each kind


def add_commands(commands, common, t):
    def command(name, run):
        added = cli.add_command(commands, common, t, name, lambda options, screen: _with_signals(run, options, screen))
        added.add_argument("--run", metavar="NUMBER", type=int, help=t("help.run_number"), dest="run_number")
        return added

    command("receive", receive).add_argument("file", metavar="FILE", help=t("help.receive_file"))
    added = command("evidence", evidence)
    added.add_argument("id", metavar="ID", help=t("help.id"))
    added.add_argument("--since", metavar="TIME", help=t("help.since"))
    added.add_argument("--until", metavar="TIME", help=t("help.until"))
    added = command("flights", flights)
    added.add_argument("number", metavar="FLIGHT", nargs="?", help=t("help.flight_number"))
    added.add_argument("--gate", metavar="GATE", help=t("help.flight_gate"))
    added.add_argument("--belt", metavar="BELT", help=t("help.flight_belt"))
    added.add_argument("--hours", metavar="N", type=float, default=3, help=t("help.flight_hours"))
    added = command("quiet", quiet)
    added.add_argument("id", metavar="ID", help=t("help.id"))
    added.add_argument("--minutes", metavar="N", type=float, default=60, help=t("help.quiet_minutes"))
    command("quarantine", quarantine)
    command("expire", expire)


def _with_signals(run, options, screen):
    with Graph(options.db, options.catalogue) as graph, Signals(options.db, options.catalogue, graph) as signals:
        screen.zone = graph.zone
        run(signals, options, screen)


def read_lines(path):
    """One JSON object in each line."""
    try:
        lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        raise Refused(problem("refused.bad_json", file=str(path), line=1, column=1)) from None
    events = []
    for number, line in enumerate(lines, 1):
        if line.strip():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise Refused(problem("refused.bad_json", file=str(path), line=number, column=error.colno)) from None
    return events


def receive(signals, options, screen):
    events = read_lines(options.file)
    count = signals.receive(signals.run(options.run_number)["number"], events, options.by)
    if screen.as_json:
        screen.data(count)
        return
    for name, number in count.items():
        screen.text(f"receive.{name}", count=number)


def evidence(signals, options, screen):
    run = signals.run(options.run_number)
    found = signals.evidence(run["number"], options.id, cli.moment(options.since, screen.zone, run["started"]),
                             cli.moment(options.until, screen.zone, run["now"]))
    if screen.as_json:
        screen.data(found)
        return
    t = screen.t
    screen.text("evidence.title", name=t.content(signals.resources[options.id]["name"]), id=options.id,
                since=screen.time(found["since"]), until=screen.time(found["until"]))
    for item in found["metrics"]:
        screen.text("evidence.metric", 1, name=t.content(signals.known[options.id][item["metric"]].name), count=item["count"],
                    **{key: cli.amount(t, item[key], item["unit"]) for key in ("lowest", "highest", "latest")})
        for key in ("late", "bad"):
            if item[key]:
                screen.text(f"evidence.{key}", 2, count=item[key])
        for gap in item["gaps"][-SHOWN:]:
            screen.text("evidence.gap", 2, since=screen.time(gap["since"]), until=screen.time(gap["until"]))
    if not found["metrics"]:
        screen.text("evidence.no_metrics", 1)
    for kind in ("log", "trace", "change", "alert"):
        part = found[kind]
        if kind == "alert" and not part["items"]:
            continue
        screen.text(f"evidence.{kind}_{part['state']}", 1, count=len(part["items"]), sources=", ".join(part["sources"]))
        for item in part["items"][-SHOWN:]:
            text = t.content(item["text"]) if "text" in item else cli.amount(t, item["duration_ms"], "ms")
            level = f"{t('level.' + item['level'])}  " if "level" in item else ""
            screen.line(f"{t.format(screen.time(item['at']))}  {level}{text}", 2)


def flights(signals, options, screen):
    run, t, words = signals.run(options.run_number), screen.t, Words(signals, screen)
    number, now, plan = run["number"], run["now"], signals.flights.plan(run["number"])
    if not plan:
        raise Refused(problem("refused.no_flights", run=str(number)))
    if options.number:
        found = signals.flights.one(number, options.number.upper())
        if screen.as_json:
            screen.data(found)
            return
        screen.line(words.flight(found))
        screen.text("flights.planned", 1, time=screen.time(found["planned"]))
        if found["turn"]:  # the same aircraft at the same gate
            screen.text(f"flights.turn_{found['kind']}", 1, number=found["turn"])
        if found["belt"]:
            screen.text("flights.belt", 1, belt=words.name(found["belt"]))
        for item in found["changes"]:
            before, after = (screen.time(item[name]) if item["field"] == "expected" else words.name(item[name])
                             for name in ("before", "after"))
            screen.text(f"flights.changed_{item['field']}", 1, time=screen.time(item["at"]), before=before, after=after)
        return
    if options.hours <= 0:
        raise Refused(problem("refused.bad_hours"))
    for place in (options.gate, options.belt):
        if place and place not in signals.known:
            raise Refused(problem("refused.unknown_resource", id=place))
    until = now + round(options.hours * 3600)
    found = {"now": times.text(now), "until": times.text(until), "load": signals.flight_load(number, now),
             "confirmed": times.text(plan["confirmed"]), "old": plan["old"], "flights": [
                 signals.flights.shown(item, now) for item in signals.flights.between(number, now, until, options.gate,
                                                                                      options.belt)]}
    if screen.as_json:
        screen.data(found)
        return
    screen.text("flights.title", now=screen.time(found["now"]), until=screen.time(found["until"]),
                load=t(f"flights.load_{found['load']}"))
    screen.text("flights.old" if found["old"] else "flights.confirmed", time=screen.time(found["confirmed"]))
    for item in found["flights"]:
        screen.line(words.flight(item), 1)
    if not found["flights"]:
        screen.text("flights.none", 1)


def quiet(signals, options, screen):
    found = signals.quiet(signals.run(options.run_number)["number"], options.id, options.minutes)
    periods = {name: found.get(name) and {"since": times.text(found[name][0]), "until": times.text(found[name][1])}
               for name in ("period", "longest")}
    if screen.as_json:
        screen.data({"resource": options.id, "state": found["state"], **periods})
        return
    words = Words(signals, screen)
    shown = periods["period"] or periods["longest"]
    key = "full" if found["state"] == "none" and not shown else found["state"]
    screen.text(f"quiet.{key}", resource=words.resource(options.id), minutes=screen.t.format(options.minutes),
                **({name: screen.time(at) for name, at in shown.items()} if shown else {}))


def quarantine(signals, options, screen):
    found = signals.quarantine(signals.run(options.run_number)["number"])
    if screen.as_json:
        screen.data(found)
        return
    for item in found:
        screen.text("quarantine.line", time=screen.time(item["at"]), source=item["source"] or "–",
                    reason=screen.t(f"quarantine.{item['reason']}", **item["values"]))
    if not found:
        screen.text("quarantine.none")


def expire(signals, options, screen):
    removed = signals.remove_old(signals.run(options.run_number)["number"], options.by)
    if screen.as_json:
        screen.data(removed)
        return
    for name, number in removed.items():
        screen.text(f"expire.{name}", count=number)
