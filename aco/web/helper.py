"""ACO asks the LLM by itself, beside the run: the run never waits for an answer, and goes the same way without one."""
import contextlib
import threading

from ..pkg.errors import Refused, log_error
from .views import Areas

EVERY_S = 2  # between two looks at the incidents of a run that goes on
WAIT_S = 3  # for a look that has begun


class Helper:
    def __init__(self, place, runs):
        self.place, self.runs = place, runs
        self.thread, self.end = None, threading.Event()
        self.asking = None  # {"task", "incident"} while the LLM is asked

    def begin(self, t):
        """Looks after the run that has just begun or goes on. t: the language of the person who started it, for the answers."""
        self.stop()
        self.end = threading.Event()
        self.thread = threading.Thread(target=self._go, args=(t, self.end), name="llm", daemon=True)
        self.thread.start()

    def stop(self):
        """Ends the looks. An answer that is on its way is not waited for."""
        self.end.set()
        if self.thread and not self.asking:
            self.thread.join(WAIT_S)

    def _go(self, t, end):
        run, tried = None, set()
        try:
            while not end.is_set():
                active = self.runs.active()  # asked first, so that nothing is missed of what the run left
                with contextlib.ExitStack() as stack:
                    areas = Areas(*self.place, t, stack)
                    run = run or areas.signals.run()["number"]
                    found = areas.assistant.by_itself(run)
                    if found and found not in tried:
                        tried.add(found)
                        self._ask(areas.assistant, *found, t, end)
                        continue
                if not active:
                    return
                end.wait(EVERY_S)
        except Exception:  # the run and the pages go on
            log_error("llm")

    def _ask(self, assistant, task, incident, t, end):
        self.asking = {"task": task, "incident": incident}
        try:
            assistant.by_aco(task, incident, {"tag": t.tag, "name": t.language.meta["name"]})
        except Refused as refusal:
            if not refusal.problems[0][0].startswith("refused.incident_"):  # else it was merged or closed meanwhile
                log_error("llm")
        finally:
            if self.end is end:
                self.asking = None
