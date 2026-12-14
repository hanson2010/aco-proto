"""Commands of the collection area."""
import time

from ..graph.service import Graph
from ..pkg import cli
from ..signals.service import Signals
from .service import Collection

STEP = 5  # seconds


def add_commands(commands, common, t):
    def command(name, run):
        return cli.add_command(commands, common, t, name,
                               lambda options, screen: _with_collection(run, options, screen))

    command("load-points", load_points).add_argument("folder", metavar="FOLDER", nargs="?",
                                                     help=t("help.load_points_folder"))
    command("points", points)
    command("collect", collect).add_argument("--minutes", metavar="NUMBER", type=float, help=t("help.minutes"))


def _with_collection(run, options, screen):
    with (Graph(options.db, options.catalogue) as graph, Signals(options.db, options.catalogue, graph) as signals,
          Collection(options.db, options.catalogue, graph, signals) as found):
        screen.zone = graph.zone
        run(found, options, screen)


def load_points(area, options, screen):
    _tables(screen, area, area.load(options.by, options.folder))


def points(area, options, screen):
    _tables(screen, area, area.tables(), area.refusals())


def _tables(screen, area, tables, refusals=()):
    if screen.as_json:
        shown = [{name: value for name, value in table.items() if name != "access"} for table in tables]  # no logins
        screen.data({"tables": shown, "refusals": list(refusals)})
        return
    for table in tables:
        resource = area.signals.resources[table["controller"]]
        screen.text("points.line", name=screen.t.content(resource["name"]), id=table["controller"],
                    protocol=table["protocol"], address=table["address"], count=len(table["points"]))
    if not tables:
        screen.text("points.none")
    for item in refusals:
        screen.text("points.refusal", time=screen.time(item["at"]), id=item["controller"], request=item["request"])


def collect(area, options, screen):
    """Until the time is over or somebody stops it."""
    now = int(time.time())
    point = area.begin(options.by, now)
    if not screen.as_json:
        screen.text("collect.started", run=point.run)
        screen.out.flush()
    end, count = None if options.minutes is None else now + options.minutes * 60, 0
    try:
        while True:
            count += point.step(now)
            now += STEP
            if end is not None and now > end:
                break
            time.sleep(max(0, now - time.time()))
    except KeyboardInterrupt:
        pass
    finally:
        for reader in point.readers:
            reader.send.close()
    failing = [reader for reader in point.readers if reader.state != "answered"]
    if screen.as_json:
        screen.data({"run": point.run, "readings": count, "waiting": point.waits, "without_answer": [
            {"controller": reader.table["controller"], "protocol": reader.table["protocol"], "state": reader.state}
            for reader in failing]})
        return
    screen.text("collect.done", run=point.run, count=count)
    for reader in failing:
        screen.text(f"collect.{reader.state}", 1, id=reader.table["controller"], protocol=reader.table["protocol"],
                    address=reader.table["address"])
    if point.waits:
        screen.text("collect.waiting")
