"""The run that goes on in the background while people look at the pages. There is never more than one."""
import threading

from ..actions.service import Actions
from ..collection.service import Collection
from ..graph.service import Graph
from ..incidents.service import Incidents
from ..pkg.errors import Refused, log_error, problem
from ..signals.service import Signals
from ..simulation.service import Simulation

SPEEDS = (0, 1, 30)  # times real time; 0: as fast as possible
USUAL = 30
BEGIN = 20  # seconds in which a run either begins or is refused


class Stopped(Exception):
    """Somebody stopped the run, or the web interface is closed."""


class Runs:
    def __init__(self, database, catalogue):
        self.place, self.lock = (database, catalogue), threading.Lock()
        self.thread, self.end, self.begun = None, threading.Event(), threading.Event()
        self.error, self.speed = None, USUAL

    def active(self):
        return self.thread is not None and self.thread.is_alive()

    def state(self):
        return {"active": self.active(), "speed": self.speed, "error": self.error}

    def change(self, values, person):
        """Starts, continues or stops a run, or changes its speed."""
        what, speed = values.get("do"), values.get("speed", USUAL)
        if what not in ("start", "continue", "stop", "speed") or speed not in SPEEDS:
            raise Refused(problem("refused.bad_command", command=str(what)))
        with Graph(*self.place) as graph:
            graph.people.need(person, "run", "run" if what != "continue" else what, values.get("scenario"))
        with self.lock:
            if what == "stop":
                self.stop()
            elif what == "speed":
                self.speed = speed
            elif self.active():
                raise Refused(problem("refused.run_active"))
            else:
                self._begin(what, values, person, speed)
        return self.state()

    def _begin(self, what, values, person, speed):
        self.error, self.speed, refused = None, speed, []
        self.end, self.begun = threading.Event(), threading.Event()

        def work(simulation):
            if what == "continue":
                simulation.go_on(values.get("run"), person=person)
            else:
                seed = values.get("seed", 1)
                if not isinstance(seed, int) or isinstance(seed, bool):
                    raise Refused(problem("refused.bad_command", command=str(seed)))
                simulation.run(str(values.get("scenario")), seed, person=person,
                               limits="fixed" if values.get("fixed") else "usual", actions=not values.get("without_actions"), ask=bool(values.get("ask_cause")))

        def go():
            try:
                self._with_simulation(work)
            except Stopped:
                pass
            except Refused as refusal:
                refused.extend(refusal.problems)
            except Exception as error:  # the pages show it; the server goes on
                log_error("run")
                self.error = f"{type(error).__name__}: {error}"
            finally:
                self.begun.set()

        self.thread = threading.Thread(target=go, name="run", daemon=True)
        self.thread.start()
        self.begun.wait(BEGIN)
        if refused:
            raise Refused(*refused)

    def _with_simulation(self, work):
        place = self.place
        with (Graph(*place) as graph, Signals(*place, graph) as signals, Incidents(*place, graph, signals) as incidents,
              Actions(*place, graph, signals, incidents) as actions, Collection(*place, graph, signals) as collection,
              Simulation(*place, graph, signals, incidents, actions, collection) as simulation):
            before = [None]

            def look(now):
                self.begun.set()
                step, before[0] = 0 if before[0] is None else now - before[0], now
                if self.end.wait(max(0, step) / self.speed if self.speed else 0):
                    raise Stopped

            simulation.look = look
            work(simulation)

    def stop(self):
        self.end.set()
        if self.active():
            self.thread.join(30)
