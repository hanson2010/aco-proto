"""The same run without actions by ACO, calculated in the background on a copy of the database, so that a run shows what ACO saved."""
import contextlib
import json
import sqlite3
import tempfile
import threading
from pathlib import Path

from ..pkg.errors import Refused, log_error
from ..reviews.service import Reviews, keep_twin
from .runs import Runs, Stopped

WAIT_S = 10  # for a calculation that has to end


class Twins:
    def __init__(self, place, runs):
        self.place, self.runs = place, runs  # runs: the one of the pages, which goes first
        self.thread, self.twin, self.lock = None, None, threading.Lock()

    def want(self, item):
        """Calculates the counterpart of a finished run, unless something else goes on. The stored result changes the
        database, so that the pages look again. item: the facts of the run."""
        with self.lock:
            if self.runs.active() or self.thread and self.thread.is_alive():
                return
            self.twin = Runs(None, self.place[1])
            self.twin.speed = 0
            self.thread = threading.Thread(target=self._go, args=(item, self.twin), name="twin", daemon=True)
            self.thread.start()

    def stop(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                self.twin.end.set()
                self.thread.join(WAIT_S)

    def _go(self, item, twin):
        found = None
        try:
            found = self._calculate(item, twin)
        except Stopped:
            return  # it is calculated when somebody looks again
        except Refused:  # such as a scenario that does not exist any more
            pass
        except Exception:
            log_error("twin")
        try:
            keep_twin(self.place[0], item["run"], item["recorded"], found)
        except Exception:  # the pages go on without it
            log_error("twin")

    def _calculate(self, item, twin):
        """What the comparison needs, or None when the scenario is another one by now."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            copy, found = Path(folder) / "twin.db", []
            with contextlib.closing(sqlite3.connect(self.place[0])) as source, contextlib.closing(sqlite3.connect(copy)) as target:
                source.backup(target)
            twin.place = copy, self.place[1]

            def work(simulation):
                if json.loads(json.dumps(simulation.files.scenario(item["scenario"]))) != item["content"]:
                    return
                person = simulation.people.able("run")[0]
                run = simulation.run(item["scenario"], item["seed"], person=person, actions=False)["run"]
                with Reviews(*twin.place, simulation.graph, simulation.signals, simulation.incidents, simulation.actions, simulation) as reviews:
                    found.append(reviews.measured(run))

            twin.work(work)
        return found[0] if found else None
