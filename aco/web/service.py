"""The web interface: pages for a browser on this computer, or for people who sign in at a public address."""
import secrets
import signal
import threading
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

from ..pkg.errors import Refused, problem
from . import export
from .helper import Helper
from .runs import Runs
from .twins import Twins
from ..people.service import People
from .server import Reply, Server
from .views import Views

# The first word of every command that a page may run. The services check the rights of the person, as on the command line.
CHANGES = ("take", "confirm-cause", "check-cause", "close", "approve", "reject", "request", "clear", "report", "finish", "alarm-over", "inspected",
           "maintenance", "accept", "decline", "follow-up", "mode", "person", "choices", "explain", "suggest", "ask", "lessons",
           "draft-report", "judge", "accept-draft", "decline-draft", "runbooks", "assistant")
READS = ("incident", "action", "work-order", "review", "figures", "impact", "causes", "history", "failures", "cooling",
         "learned", "condition", "answers", "drafts", "refusals", "messages", "follow-ups", "flights", "areas", "supplies", "noise")
EXPORTS = ("review", "figures", "drafts")


# What a page may ask before its person has signed in, and while they still have to change a one-time password
OPEN = ("texts", "signin", "session")
CHANGING = OPEN + ("password", "signout")


@dataclass(frozen=True)
class Public:
    """The address at which people reach ACO on a server: url without a path, host as the browser names it."""
    url: str
    host: str


def public_address(text):
    """The public address from --public, such as https://aco.example.com."""
    found = urllib.parse.urlsplit(text or "")
    if found.scheme not in ("http", "https") or not found.hostname or found.path not in ("", "/") or found.query \
            or found.fragment or found.username or found.password:
        raise Refused(problem("refused.bad_public", address=str(text)))
    host = found.netloc.lower()
    return Public(f"{found.scheme}://{host}", host)


class Web:
    def __init__(self, database, catalogue, execute, person, t, port=0, host="127.0.0.1", public=None):
        """person: who started it; port 0 takes any free one. public: a Public address; then people sign in."""
        self.place, self.execute, self.person, self.t, self.public = (database, catalogue), execute, person, t, public
        self.key = secrets.token_urlsafe(24)  # only the pages of this start know it
        self.runs = Runs(*self.place)
        self.views, self.helper = Views(*self.place, self.runs, Twins(self.place, self.runs)), Helper(self.place, self.runs)
        self.stopped = threading.Event()
        start = {"key": self.key, "person": None if public else person, "language": t.tag, "public": bool(public)}
        try:
            self.server = Server(port, self.key, self._answer, start, host, public)
        except OSError:
            self.views.close()
            raise Refused(problem("refused.port_used", address=f"{host}:{port}")) from None

    @property
    def address(self):
        return self.server.address

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.helper.stop()
        self.runs.stop()
        self.views.twins.stop()
        self.server.close()
        self.views.close()

    def run(self):
        """Until Ctrl+C, or until the service manager stops it: both end like Ctrl+C, with the active run stopped."""
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, _interrupt)
        try:
            self.server.serve_forever()
        except KeyboardInterrupt:
            pass

    def _answer(self, change, name, values, asked):
        """Data for a page, a Reply, or a document (name of the file, text). change: whether the request may change
        something. asked: person, token, address and language of the request."""
        t = self.t.in_language(asked["language"])
        try:
            if name == "texts" and not change:
                if not self.public:
                    return self.views.texts(t)
                return {**self.views.texts(t), "can_sign_in": self._can_sign_in()}
            if self.public:
                found = self._signed_in(change, name, values, asked, t)
                if isinstance(found, Reply):
                    return found
                person = found
            else:
                person = asked["person"]
            if name == "people" and not change:
                return self.views.people(t)  # needed before a person is chosen
            self.views.need(person)
            if name == "do" and change:
                return {"lines": self._command(values, CHANGES + READS, person, t)}
            if name == "show" and not change:
                return {"lines": self._command(values, READS, person, t)}
            if name == "run" and change:
                found = self.runs.change(values, person)
                if values.get("do") in ("start", "continue"):
                    self.helper.begin(t)
                return found
            if name == "sample" and change:
                return {"lines": self._sample(person, t)}
            if name == "own" and change:
                return self.views.set_own(values, person)
            if name == "export" and not change:
                arguments = values.get("arguments", [])
                lines = self._command(values, EXPORTS, person, t)
                return export.file_name(arguments), export.document(t, lines, arguments, person)
            if name == "state" and not change:
                return {**self.views.state(person), "asking": self.helper.asking}
            if not change and name in self.views.pages:
                return self.views.page(name, values, person, t)
        except Refused as refusal:
            if self.public and name in CHANGING:
                return Reply({"refused": [t(key, **found) for key, found in refusal.problems]})
            empty = any(key == "refused.no_resources" for key, _ in refusal.problems)  # the pages offer the sample then
            # resources that a refusal is about, such as those with active alerts: the pages link to them
            resources = sorted({name for _, found in refusal.problems for name in found.get("resources", ())})
            return {"refused": [t(key, **found) for key, found in refusal.problems], **({"empty": True} if empty else {}),
                    **({"resources": resources} if resources else {})}
        return None

    def _can_sign_in(self):
        """Whether anyone has a password: otherwise the sign-in page says how the first admin is made."""
        try:
            with People(self.place[0]) as people:
                return any(item["password_set"] for item in people.list())
        except Refused:  # no database yet
            return False

    def _signed_in(self, change, name, values, asked, t):
        """The person of the sign-in, or a Reply: to the sign-in itself, or refusing the request without one."""
        token, address = asked["token"], asked["address"]
        with People(self.place[0]) as people:
            if name == "signin" and change:
                token = people.sign_in(values.get("name"), values.get("password"), address)
                return Reply(people.session(token), cookie=token)
            if name == "signout" and change:
                people.sign_out(token)
                return Reply({}, cookie="")
            found = people.session(token)
            if found is None:
                return Reply({"refused": [t("refused.signed_out")], "signin": True}, 401, cookie="" if token else None)
            if name == "session" and not change:
                return Reply(found)
            if name == "password" and change:
                token = people.change_password(found["person"], values.get("old"), values.get("new"), address)
                return Reply({"person": found["person"], "must_change": False}, cookie=token)
            if found["must_change"]:
                return Reply({"refused": [t("refused.must_change")], "must_change": True}, 401)
            if name == "reset" and change:
                return Reply({"name": values.get("name"), "password": people.reset_password(values.get("name"), found["person"])})
            return found["person"]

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


def _interrupt(number, frame):
    raise KeyboardInterrupt
