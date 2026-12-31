"""A small catalogue and helpers for the tests."""
import contextlib
import functools
import io
import json
import os
import random
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aco.__main__ import main
from aco.actions.service import Actions
from aco.collection.service import Collection
from aco.graph.service import Graph
from aco.incidents.service import Incidents
from aco.people.service import People
from aco.pkg import cli, i18n, settings, times
from aco.pkg.errors import Refused
from aco.reviews.service import Reviews
from aco.signals.service import Signals
from aco.simulation.service import Simulation

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "catalogue"
THIS_COMPUTER = shutil.ignore_patterns("*.local.json")  # settings of the computer, such as a longer wait for the model
OWN_SCENARIOS = Path(__file__).parent / "scenarios"  # scenarios for tests only, not offered to people

# Names are Chinese so that English words in an output can only come from the program.
TYPES = {
    "database": {"domain": "IT", "name": "数据库"},
    "application": {"domain": "IT", "name": "应用"},
    "host": {"domain": "IT", "name": "服务器"},
    "conveyor": {"domain": "MEC", "name": "输送机", "fields": {
        "length_m": {"kind": "number", "name": "长度", "required": True},
        "model": {"kind": "text", "name": "型号"},
        "reversible": {"kind": "boolean", "name": "可反转"},
        "protocol": {"kind": "choice", "name": "协议", "choices": ["A", "B"]}}},
    "circuit": {"domain": "MEC", "name": "回路"},
    "boarding-bridge": {"domain": "MEC", "name": "登机桥", "always_safety_critical": True},
    "room": {"domain": "APT", "name": "机房", "location": True},
    "service": {"domain": "APT", "name": "服务", "airport_service": True},
}
SYSTEMS = {"handling": {"en": "Handling", "zh-CN": "行李系统"}, "network": {"en": "Network", "zh-CN": "网络系统"}}
SETTINGS = {"confidence_limit": 0.7, "recheck_days": 180, "utc_offset": "+08:00"}
RELATIONS = {"RUNS_ON": "source", "DEPENDS_ON": "source", "LOCATED_IN": "source",
             "POWERS": "target", "CONTROLS": "target", "SERVES": "target", "LINKS_TO": "none",
             "STANDBY_FOR": "none"}

HALL, ROOM = "apt:room:hall", "apt:room:server-room"
DATABASE, SERVICE, GATEWAY = "it:database:db", "it:application:core", "it:application:gateway"
HOST, CONVEYOR, CIRCUIT = "it:host:h1", "mec:conveyor:c1", "mec:circuit:p1"
DISPLAYS = "apt:service:displays"

DAY, HOUR = 86400, 3600
BELT = "mec:conveyor:cv-t3-003"  # of the sample airport
NOW = int(times.parse("2026-12-12T00:00:00+08:00").timestamp())


def slow(test):
    """Marks a test of 12 seconds or more. python -m tests leaves it out, python -m tests --all does not."""
    test.slow = True
    return test


def resource(identifier, **changes):
    item = {"id": identifier, "name": "名称", "criticality": "P1"}
    if not identifier.startswith("apt:"):
        item.update(location=ROOM, team="班组", status="in_service")
    if ":conveyor:" in identifier:
        item.update(location=HALL, fields={"length_m": 10})
    return {**item, **changes}


def relation(source, kind, target, **trust):
    return {"source": source, "type": kind, "target": target, **trust}


def sample():
    """The displays are served by a gateway, which depends on a service, which depends on a database."""
    return ([resource(identifier) for identifier in
             (HALL, ROOM, DATABASE, SERVICE, GATEWAY, HOST, CONVEYOR, CIRCUIT, DISPLAYS)],
            [relation(GATEWAY, "DEPENDS_ON", SERVICE), relation(SERVICE, "DEPENDS_ON", DATABASE),
             relation(DATABASE, "RUNS_ON", HOST), relation(GATEWAY, "SERVES", DISPLAYS),
             relation(CIRCUIT, "POWERS", CONVEYOR), relation(CIRCUIT, "POWERS", HOST)])


def write_json(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")


def enter(database):
    """Two admins, two supervisors, an engineer and a duty manager."""
    with People(database, create=True) as people:
        if not people.list():
            for name, role in (("Li", "admin"), ("Wang", "admin"), ("Zhao", "supervisor"), ("Sun", "supervisor"), ("Qian", "engineer"), ("Chen", "duty-manager")):
                people.set_role(name, role, "Li")


class Case(unittest.TestCase):
    """Every test has its own folder, database and settings."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        # nor the model of this computer: the tests use a stand-in
        kept = {name: value for name, value in os.environ.items()
                if name not in ("LC_ALL", "LC_MESSAGES", "LANG") and not name.startswith("ACO_LLM_")}
        for patch in (mock.patch.dict(os.environ, {**kept, "ACO_HOME": str(self.folder / "home")}, clear=True),
                      mock.patch.object(i18n, "system_language", lambda: None),
                      mock.patch.object(cli, "DATABASE", self.folder / "default.db")):  # never the real one
            patch.start()
            self.addCleanup(patch.stop)
        self.catalogue, self.database = self.folder / "catalogue", self.folder / "aco.db"
        for name, definition in TYPES.items():
            write_json(self.catalogue / f"types/{name}.json", definition)
        write_json(self.catalogue / "relations.json",
                   {name: {"affected": affected, "name": "关系", "reverse": "反向关系"} for name, affected in RELATIONS.items()})
        write_json(self.catalogue / "settings.json", SETTINGS)
        write_json(self.catalogue / "systems.json", SYSTEMS)
        settings.save(person="Zhao")

    def change_file(self, name, change):
        path = self.catalogue / f"{name}.json"
        content = json.loads(path.read_text(encoding="utf-8"))
        change(content)
        write_json(path, content)

    def fewer_readings(self, senders):
        """Equipment scenarios with fewer readings: every 5 minutes, and only of some conveyors."""
        for name in ("conveyor", "sorter", "escalator", "controller"):
            self.change_file(f"metrics/{name}", lambda content: [item.update(interval_s=300) for item in content.values()])
        for name in ("baggage-1", "baggage-2", "escalators"):
            self.change_file(f"points/{name}", lambda content: [item.update(interval_s=300)
                                                                     for item in content["points"]])
        for path in (self.catalogue / "scenarios").glob("*-*.json"):
            if path.stem.startswith("escalator-"):
                self.change_file(f"scenarios/{path.stem}", lambda content: content.update(step_s=300))
            elif path.stem.startswith("conveyor-"):
                self.change_file(f"scenarios/{path.stem}", lambda content: content.update(
                    step_s=300, senders=senders,
                    faults=[fault for fault in content["faults"] if fault["target"] in senders]))

    def files(self, resources=(), relations=(), name="files"):
        folder = self.folder / name
        write_json(folder / "content.json", {"resources": list(resources), "relations": list(relations)})
        return folder

    def graph(self):
        enter(self.database)
        graph = Graph(self.database, self.catalogue, create=True)
        self.addCleanup(graph.close)
        return graph

    def load(self, resources=(), relations=(), source="main", person="Li", **options):
        return self.graph().load(self.files(resources, relations), source, person, **options)

    def problems(self, call, *arguments, **options):
        with self.assertRaises(Refused) as caught:
            call(*arguments, **options)
        return caught.exception.problems

    def run_aco(self, *arguments, locales=i18n.LOCALES, own=True):
        """Exit code, output and error output of one command."""
        if own:
            arguments = (*arguments, "--db", str(self.database), "--catalogue", str(self.catalogue))
        out, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(error):
            try:
                code = main(list(arguments), locales)
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), error.getvalue()


def ids(hits):
    return [hit["id"] for hit in hits]


def paths(result):
    return {hit["id"]: [step["id"] for step in hit["path"]] for hit in result["services"] + result["resources"]}


class Airport(Case):
    """The sample airport in a catalogue of its own, so that a test can change the files."""
    loaded = None

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.catalogue)
        shutil.copytree(CATALOGUE, self.catalogue, ignore=THIS_COMPUTER)
        if Airport.loaded is None:  # loading once is enough for all tests
            enter(self.database)
            with Graph(self.database, self.catalogue, create=True) as graph:
                graph.load(self.catalogue / "airport", "airport", "Li")
            Airport.loaded = self.database.read_bytes()
        self.database.write_bytes(Airport.loaded)

    def own_scenario(self, *names):
        """Copies scenarios that only tests use into the catalogue of the test."""
        for name in names:
            shutil.copy(OWN_SCENARIOS / f"{name}.json", self.catalogue / "scenarios" / f"{name}.json")

    def open(self, graph=None):
        """The services of all areas. graph: another graph for the analysis only."""
        areas = []
        for area in (Graph, Signals, Incidents, Actions, Collection, Simulation, Reviews):
            used = [graph or areas[0], areas[1]] if area is Incidents else areas[:2] if area is Collection else \
                [*areas[:4], areas[5]] if area is Reviews else areas
            areas.append(area(self.database, self.catalogue, *used))
            self.addCleanup(areas[-1].close if area in (Graph, Collection) else areas[-1].store.close)
        (self.graph_area, self.signals, self.incidents, self.actions, self.collection, self.simulation,
         self.reviews) = areas
        # Li works in every test that names nobody else.
        for name in ("run", "go_on"):
            setattr(self.simulation, name, functools.partial(getattr(self.simulation, name), person="Li"))
        return areas

    def close_all(self):
        for area in (self.graph_area, self.signals, self.incidents, self.actions, self.simulation, self.reviews):
            area.store.close()
        self.collection.close()
        self.graph_area.people.close()

    def again(self):
        """The next start of the program, with the same database."""
        self.close_all()
        self.open()

    def act(self):
        self.actions.set_mode("act", "Li")

    def quick(self, senders):
        self.fewer_readings(senders)
        self.open()
        self.collection.load("Li")

    def scenario(self, base="configuration-fault", **changes):
        """Writes a changed copy of a scenario and returns its name."""
        content = json.loads((self.catalogue / f"scenarios/{base}.json").read_text(encoding="utf-8"))
        write_json(self.catalogue / "scenarios/changed.json", {**content, **changes})
        return "changed"

    def fault(self, target, spread=(), **content):
        write_json(self.catalogue / "faults/own.json", {"name": "故障", "target": content, "spread": list(spread)})
        return {"fault": "own", "target": target, "at_minute": 10, "minutes": 10}

    def unknown(self):
        """A scenario with one abnormal metric, whose cause stays unknown because no logs or traces can be read."""
        fault = self.fault("it:gateway:flight-info", metrics={"response_time": {"factor": 8}})
        return self.scenario(changes=[], faults=[{**fault, "spread": False}],
                             unreadable=[{"source": name, "at_minute": 1} for name in ("logs", "traces")])

    def run_scenario(self, name="configuration-fault", **options):
        """Runs a scenario and returns its first incident, or None."""
        self.result = self.simulation.run(name, **options)
        found = self.incidents.list(self.result["run"])
        return self.incidents.show(found[0]["number"]) if found else None


class BeltReadings(Airport):
    """A few conveyors, whose readings the test writes itself, every 5 minutes."""

    def setUp(self):
        super().setUp()
        self.change_file("metrics/conveyor", lambda content: [item.update(interval_s=300) for item in content.values()])
        self.open()
        self.number = self.signals.start_run(NOW)
        self.signals.take(self.number, [{"kind": "source", "source": "belts", "at": times.text(NOW), "covers": ["metric"],
                                         "resources": [BELT], "state": "readable"}])
        self.chance = random.Random(1)

    def write(self, since, until, resource=BELT, quality="good", leave_out=(), **factors):
        """Readings of a conveyor. Each factor is a number, or a function of the time."""
        events = []
        self.signals.move_clock(self.number, max(until, self.signals.run(self.number)["now"]))
        for at in range(since, until, 300):
            load = 12 + 8 * ((at // HOUR) % 24 - 12) / 12
            values = {"load": load, "speed": 2.0, "motor_current": 9 * (1 + 0.0125 * load), "vibration": 2 + 0.0125 * load,
                      "temperature": 48, "belt_tension": 3}
            steady = {"barrier_misses": 3, "barrier_covered": 1.5, "fault_code": 0, "waiting_bags": 3}
            for name, value in {**values, **steady}.items():
                factor = factors.get(name, 1)
                value *= (factor(at) if callable(factor) else factor) * (1 if name in steady else self.chance.gauss(1, 0.01))
                if name not in leave_out:
                    events.append({"kind": "metric", "source": "belts", "resource": resource, "metric": name,
                                   "at": times.text(at), "value": value, "quality": quality,
                                   "unit": self.signals.known[resource][name].unit})
        self.assertEqual(self.signals.take(self.number, events)["quarantined"], 0)

    def go(self, since, until, step=300, **factors):
        """Readings arrive, and the incidents look at them."""
        for at in range(since, until, step):
            self.signals.move_clock(self.number, at)
            self.write(at, min(at + 1, until), **factors)
            self.incidents.step(self.number, at)
