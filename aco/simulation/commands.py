"""Commands of the simulation area."""
import contextlib
import sys
import time

from ..actions.service import Actions
from ..collection.service import Collection
from ..graph.service import Graph
from ..incidents.service import Incidents
from ..pkg import cli
from ..pkg.words import Words, simulated_time, version_lines
from ..signals.service import Signals
from .service import Simulation


def add_commands(commands, common, t):
    def command(name, run):
        return cli.add_command(commands, common, t, name,
                               lambda options, screen: _with_simulation(run, options, screen))

    command("scenarios", scenarios)
    added = command("run", run_scenario)
    added.add_argument("name", metavar="SCENARIO", help=t("help.run_scenario"))
    added.add_argument("--seed", metavar="NUMBER", type=int, default=1, help=t("help.run_seed"))
    added.add_argument("--real-time", action="store_true", help=t("help.run_real_time"))
    added.add_argument("--limits", choices=("usual", "fixed"), default="usual", help=t("help.run_limits"))
    added.add_argument("--without-actions", action="store_true", help=t("help.run_without_actions"))
    added.add_argument("--ask-cause", action="store_true", help=t("help.run_ask_cause"))
    added = command("continue", go_on)
    added.add_argument("--run", metavar="NUMBER", type=int, help=t("help.continue_run"), dest="run_number")
    added.add_argument("--minutes", metavar="NUMBER", type=float, help=t("help.continue_minutes"))
    added.add_argument("--real-time", action="store_true", help=t("help.run_real_time"))
    command("runs", runs)
    added = command("learn", learn)
    added.add_argument("--runs", metavar="NUMBER", type=int, help=t("help.learn_runs"))
    added.add_argument("--seed", metavar="NUMBER", type=int, default=1, help=t("help.run_seed"))
    added = command("equipment", equipment)
    added.add_argument("scenario", metavar="SCENARIO", nargs="?", default="conveyor-week",
                       help=t("help.equipment_scenario"))
    added.add_argument("--minutes", metavar="NUMBER", type=float, help=t("help.minutes"))


def _with_simulation(run, options, screen):
    folder = options.catalogue
    with (Graph(options.db, folder) as graph, Signals(options.db, folder, graph) as signals,
          Incidents(options.db, folder, graph, signals) as incidents,
          Actions(options.db, folder, graph, signals, incidents) as actions,
          Collection(options.db, folder, graph, signals) as collection,
          Simulation(options.db, folder, graph, signals, incidents, actions, collection) as simulation):
        screen.zone = graph.zone
        if not screen.as_json and sys.stderr.isatty():
            simulation.progress = lambda day, days: print(screen.t("run.day", day=day, days=days), file=sys.stderr)
        run(simulation, options, screen)


def scenarios(simulation, options, screen):
    t, found = screen.t, simulation.scenario_groups()
    if screen.as_json:
        screen.data(found)
        return
    for group in found:
        screen.line(t.content(group["name"]) if group["name"] else t("scenario.other"))
        for item in group["scenarios"]:
            title = t.content(item["title"])
            screen.line(f"{item['name']}  {title if item['minutes'] is None else t('scenario.line', title=title, time=simulated_time(t, item['minutes']))}", 1)


def learn(simulation, options, screen):
    number = simulation.learn(options.runs, options.seed, person=options.by)
    found = next(item for item in simulation.incidents.learned.list()["versions"] if item["number"] == number)
    if screen.as_json:
        screen.data(found)
        return
    screen.text("learned.made", number=number, runs=found["runs"])
    for line in version_lines(screen, found):
        screen.line(line, 1)
    if not found["refused"]:
        screen.text("learned.next", number=number)


def run_scenario(simulation, options, screen):
    _result(simulation, simulation.run(options.name, options.seed, options.real_time, person=options.by,
                                       limits=options.limits, actions=not options.without_actions, ask=options.ask_cause), screen)


def go_on(simulation, options, screen):
    _result(simulation, simulation.go_on(options.run_number, options.minutes, options.real_time,
                                         person=options.by), screen)


def equipment(simulation, options, screen):
    """Until the time is over or somebody stops it."""
    network = simulation.equipment(options.scenario, options.by)
    controllers = [server.controller for server in network.servers]
    if not screen.as_json:
        for controller in controllers:
            table = controller.table
            screen.text("equipment.started", id=table["controller"], address=table["address"],
                        protocol=table["protocol"],
                        name=screen.t.content(simulation.signals.resources[table["controller"]]["name"]))
        screen.text("equipment.stop")
        screen.out.flush()
    end = None if options.minutes is None else time.monotonic() + options.minutes * 60
    with contextlib.suppress(KeyboardInterrupt):
        while end is None or time.monotonic() < end:
            time.sleep(0.2)
    network.close()
    count, writes = (sum(getattr(item, name) for item in controllers) for name in ("asked", "writes"))
    if screen.as_json:
        screen.data({"answered": count, "writes_refused": writes})
    else:
        screen.text("equipment.done", count=count, writes=writes)


def _result(simulation, result, screen):
    if screen.as_json:
        screen.data(result)
        return
    t, waits = screen.t, result["state"] == "waiting"
    scenario, = (item["scenario"] for item in simulation.runs() if item["run"] == result["run"])
    if waits:
        screen.text("run.waits", run=result["run"], scenario=scenario, time=screen.time(result["at"]))
    else:
        screen.text("run.done", run=result["run"], scenario=scenario)
    found = [item for item in simulation.incidents.list(result["run"]) if item["state"] != "merged"]
    for item in found:
        screen.text("run.incident", 1, number=item["number"], alerts=item["alerts"], resource=item["cause"],
                    priority=item["priority"] or "–")
        for action in simulation.actions.list(incident=item["number"]):
            screen.text("run.action", 2, number=action["number"], name=t.content(action["name"]),
                        state=t(f"action.state_{action['state']}"))
        for order in simulation.actions.work_orders(incident=item["number"]):
            key, values = order["reason"]
            screen.text("run.work_order", 2, number=order["number"], reason=t(key, **values))
    if waits:
        words = Words(simulation.signals, screen)
        for number in result["causes"]:
            screen.text("run.next_cause", number=number)
            found = simulation.incidents.suggestion(number)
            for line in words.suggestion(found):
                screen.line(line, 1)
            if found:
                screen.text("run.next_confirm", 1, number=number, cause=found["cause"])
                screen.text("run.next_send", 1, number=number)
        for number in result["checks"]:
            screen.text("run.next_check", number=number, resource=words.resource(simulation.actions.work_order(number)["resource"]))
        screen.text("run.next_decide" if result["actions"] else "run.next_continue")
        return
    screen.text("run.right" if result["score"]["right"] else "run.wrong")
    for check in result["score"]["checks"]:
        if not check["right"]:
            screen.text(f"run.wrong_{check['check']}", 1, resource=check.get("resource", ""),
                        expected=_word(t, check["check"], check["expected"]),
                        found=_word(t, check["check"], check["found"]))


def _word(t, check, value):
    """Identifiers and numbers stay as they are; the other values are words."""
    if check == "kind" or check == "not_allowed":
        return t(f"state.{value}" if value in ("abnormal", "normal") else f"cause.{value}")
    if check == "crowded":
        return ", ".join(value) or t("run.none")
    if value in ("unknown", "none"):
        return t(f"run.{value}")
    return value


def runs(simulation, options, screen):
    found = simulation.runs()
    if screen.as_json:
        screen.data(found)
        return
    for item in found:
        result = "waiting" if item["state"] == "waiting" else "stopped" if item["right"] is None else "as_expected" if item["right"] else "not_as_expected"
        screen.text("run.line", run=item["run"], scenario=item["scenario"], seed=item["seed"],
                    time=screen.time(item["started"]), result=screen.t(f"run.{result}"))
        if item["limits"] == "fixed":
            screen.text("run.fixed_limits", 1)
        if not item["actions"]:
            screen.text("run.without_actions", 1)
    if not found:
        screen.text("run.no_runs")
