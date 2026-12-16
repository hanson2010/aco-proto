"""The web interface: pages for a browser on this computer."""
import secrets
import threading
from pathlib import Path

from ..pkg.errors import Refused, problem
from . import export
from .runs import Runs
from .server import Server
from .views import Views

# The first word of every command that a page may run. The services check the rights of the person, as on the command line.
CHANGES = ("take", "confirm-cause", "close", "approve", "reject", "request", "clear", "report", "finish", "alarm-over", "inspected",
           "maintenance", "accept", "decline", "follow-up", "mode", "person", "choices", "explain", "suggest", "ask", "lessons",
           "draft-report", "judge", "accept-draft", "decline-draft", "assistant")
READS = ("incident", "action", "work-order", "review", "figures", "compare", "impact", "causes", "history", "failures", "cooling",
         "learned", "condition", "answers", "drafts", "refusals", "messages", "follow-ups", "flights", "areas", "supplies", "noise")
EXPORTS = ("review", "figures", "compare", "drafts")


class Web:
    def __init__(self, database, catalogue, execute, person, t, port=0):
        """person: who started it; port 0 takes any free one."""
        self.place, self.execute, self.person, self.t = (database, catalogue), execute, person, t
        self.key = secrets.token_urlsafe(24)  # only the pages of this start know it
        self.runs = Runs(*self.place)
        self.views = Views(*self.place, self.runs)
        self.stopped = threading.Event()
        try:
            self.server = Server(port, self.key, self._answer, {"key": self.key, "person": person, "language": t.tag})
        except OSError:
            self.views.close()
            raise Refused(problem("refused.port_used", address=f"127.0.0.1:{port}")) from None

    @property
    def address(self):
        return self.server.address

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.runs.stop()
        self.server.close()
        self.views.close()

    def run(self):
        try:
            self.server.serve_forever()
        except KeyboardInterrupt:
            pass

    def _answer(self, change, name, values, person, language):
        """Data for a page, or a document (name of the file, text). change: whether the request may change something."""
        t = self.t.in_language(language)
        try:
            if name == "people" and not change:
                return self.views.people(t)  # needed before a person is chosen
            self.views.need(person)
            if name == "do" and change:
                return {"lines": self._command(values, CHANGES + READS, person, t)}
            if name == "show" and not change:
                return {"lines": self._command(values, READS, person, t)}
            if name == "run" and change:
                return self.runs.change(values, person)
            if name == "sample" and change:
                return {"lines": self._sample(person, t)}
            if name == "own" and change:
                return self.views.set_own(values, person)
            if name == "export" and not change:
                arguments = values.get("arguments", [])
                lines = self._command(values, EXPORTS, person, t)
                return export.file_name(arguments), export.document(t, lines, arguments, person)
            if name == "state" and not change:
                return self.views.state(person)
            if not change and name in self.views.pages:
                return self.views.page(name, values, person, t)
        except Refused as refusal:
            empty = any(key == "refused.no_resources" for key, _ in refusal.problems)  # the pages offer the sample then
            # resources that a refusal is about, such as those with active alerts: the pages link to them
            resources = sorted({name for _, found in refusal.problems for name in found.get("resources", ())})
            return {"refused": [t(key, **found) for key, found in refusal.problems], **({"empty": True} if empty else {}),
                    **({"resources": resources} if resources else {})}
        return None

    def _sample(self, person, t):
        """Loads the sample airport, its measuring points and failures, as the README does. Only an admin, and only these
        folders: loading other data stays with the commands."""
        self.views.need(person, "manage", "sample")
        catalogue = Path(self.place[1])
        return [line for arguments in (["load", str(catalogue / "airport"), "--source", "airport"], ["load-points"], ["load-failures"])
                for line in self.execute(arguments, person, t.tag, *self.place)]

    def _command(self, values, allowed, person, t):
        arguments = values.get("arguments", [])
        if not arguments or arguments[0] not in allowed or not all(isinstance(item, str) for item in arguments):
            raise Refused(problem("refused.bad_command", command=" ".join(map(str, arguments))))
        return self.execute(arguments, person, t.tag, *self.place)
