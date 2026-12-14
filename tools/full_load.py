"""Runs the configuration fault while the whole sample airport sends data, and reports the load.

    python tools/full_load.py [--minutes 60] [--real-time]

Every IT component gets at least 5 metrics every 15 seconds, equipment 6 every 5 seconds, and power circuits
4 every 60 seconds. Everything happens in a temporary folder.
"""
import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aco.actions.service import Actions  # noqa: E402
from aco.collection.service import Collection  # noqa: E402
from aco.graph.service import Graph  # noqa: E402
from aco.incidents.service import Incidents  # noqa: E402
from aco.people.service import People  # noqa: E402
from aco.signals.service import Signals  # noqa: E402
from aco.simulation.files import STEP  # noqa: E402
from aco.simulation.service import Simulation  # noqa: E402


def change(path, edit):
    content = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    edit(content)
    path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")


def prepare(catalogue, minutes):
    """Gives every type enough metrics and lets every resource send them. Returns the number of points."""
    types = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in (catalogue / "types").glob("*.json")}
    usual = json.loads((catalogue / "usual.json").read_text(encoding="utf-8"))
    senders = [item["id"] for path in (catalogue / "airport").glob("*.json")
               for item in json.loads(path.read_text(encoding="utf-8")).get("resources", [])
               if not item["id"].startswith("apt:")]
    count = 0
    for kind in sorted({sender.split(":")[1] for sender in senders}):
        number, interval = (4, 60) if kind == "circuit" else (5, 15) if types[kind]["domain"] == "IT" else (6, 5)

        def fill(metrics):
            for place in range(sum("only_with" not in metric for metric in metrics.values()), number):
                metrics[f"load_{place}"] = {"name": f"load {place}", "unit": "%", "interval_s": interval,
                                            "abnormal": "high", "smallest_change": 5}

        change(catalogue / f"metrics/{kind}.json", fill)
        metrics = json.loads((catalogue / f"metrics/{kind}.json").read_text(encoding="utf-8"))
        known = usual.setdefault(kind, {"metrics": {}})["metrics"]
        for name in metrics:
            known.setdefault(name, {"usual": 40, "daily": 0.2, "noise": 0.05, "highest": 100})
        count += sum("only_with" not in metric for metric in metrics.values()) * sum(sender.split(":")[1] == kind for sender in senders)
    (catalogue / "usual.json").write_text(json.dumps(usual, ensure_ascii=False), encoding="utf-8")
    change(catalogue / "scenarios/configuration-fault.json",
           lambda content: content.update(senders=senders, minutes=minutes))
    return len(senders), count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=int, default=60)
    parser.add_argument("--real-time", action="store_true")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        catalogue, database = Path(folder) / "catalogue", Path(folder) / "aco.db"
        shutil.copytree(ROOT / "catalogue", catalogue)
        resources, points = prepare(catalogue, options.minutes)
        with People(database, create=True) as people:
            people.set_role("full load", "admin", None)
        with Graph(database, catalogue, create=True) as graph:
            graph.load(catalogue / "airport", "airport", "full load")
            with (Signals(database, catalogue, graph) as signals, Incidents(database, catalogue, graph, signals) as found,
                  Actions(database, catalogue, graph, signals, found, create=True) as actions,
                  Collection(database, catalogue, graph, signals, create=True) as collection,
                  Simulation(database, catalogue, graph, signals, found, actions, collection) as simulation):
                before = time.monotonic()
                result = simulation.run("configuration-fault", real_time=options.real_time, person="full load")
                spent = time.monotonic() - before
                run = signals.run(result["run"])
                expected = sum((run["now"] - run["started"]) // metric.interval + 1
                               for metrics in signals.expected(run["number"]).values() for metric in metrics.values())
                stored = signals.store.rows("SELECT count(*) FROM signals_reading WHERE at >= ?", run["started"])[0][0]
                events = signals.store.rows("SELECT count(*) FROM signals_event")[0][0]
                print(f"resources {resources}, points {points}, simulated minutes {options.minutes}")
                print(f"readings expected {expected}, stored {stored}, rejected {len(signals.quarantine(run['number']))}")
                print(f"logs, traces and changes {events}, for a day {events * 1440 // options.minutes}")
                print(f"time spent {spent:.0f} s, slowest step {simulation.slowest:.2f} s of {STEP} s")
                print(f"incidents {[(item['cause'], item['alerts']) for item in found.list(run['number'])]},"
                      f" result as expected: {result['score']['right']}")
    return 0 if stored == expected and simulation.slowest < STEP else 1


if __name__ == "__main__":
    sys.exit(main())
