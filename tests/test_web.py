"""The web interface: requests, rights, data of the pages, runs in the background, documents, and the pages in a browser."""
import concurrent.futures
import contextlib
import functools
import http.client
import io
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from aco.__main__ import execute
from aco.pkg import i18n
from aco.pkg import times as moments
from aco.pkg.errors import Refused
from aco.web import server, views
from aco.web.plans import read_plans
from aco.people.service import People
from aco.web.service import CHANGES, EXPORTS, READS, Web, public_address

from .support import CATALOGUE, Airport, Case, slow
from .test_assistant import CORE, DATABASE, GATEWAY, WithModel, of, said

PAGES = ("names", "overview", "supervisor", "engineer", "reviews", "simulation", "settings")
KEYS = re.compile(r"\b[tT]\('(\w+)'|none\('(\w+)'\)")  # texts that the scripts ask for by name
CONCEPTS = ("types", "resources", "fields", "relations", "rules", "actions")
RULES = {"checked": ("type", "needed", "fields", "range", "critical", "place", "ends"), "concluded": ("spread", "location", "service", "certain"),
         "acting": ("advice", "approval", "cause", "alarm")}
FAMILIES = {  # texts whose names are put together from a value
    "case_state": ("proposed", "accepted", "declined"), "level_tip": ("P0", "P1", "P2", "P3"), "tier_tip": ("T1", "T2", "T3"),
    "help": ("start", "model", "incidents", "airport", "working", "reference"), "chart_key": ("incident", "alarm", "maintenance"),
    "group_by": ("type", "system"), "group_in": ("type", "system"), "paused": ("cause", "check", "action", "hand"), "spreads": ("source", "target", "none"),
    "kind": ("text", "number", "boolean", "choice"), "arrow": ("reads", "fails"), "rules": tuple(RULES), "score": ("explains", "abnormal", "first", "logs", "traces", "unknown", "confirm", "likely"), "score_short": ("explains", "abnormal", "first", "logs", "traces"), "rule": tuple(rule for group in RULES.values() for rule in group),
    "rules_checked": ("about",), "rules_concluded": ("about",), "rules_acting": ("about",),
    **{f"concept_{name}": ("word", "about") for name in CONCEPTS}, "concept": CONCEPTS,
    "flight": ("affected", "at_risk"), "group": ("change", "alert", "log", "incident", "action", "order", "review"),
    "step": ("detected", "cause", "proposal", "approval", "action", "check", "review", "lesson"), "risk": ("low", "medium", "high"),
    "mode": ("act", "advice", "act_about", "advice_about"), "incident": ("closed", "merged"), "view": ("technical", "business"),
    "run": ("running", "waiting", "finished", "stopped"), "llm": ("on", "off", "not_set"), "agent": ("off", "not_set"), "asking": ("explain", "suggest"), "lane": ("services", "IT", "MEC", "places"),
    "was": ("failing", "at_risk", "unknown"), "agreement": ("first", "other", "outside"),
    "origin": ("agreed", "against", "confirmed", "unconfirmed"), "quality": ("uncertain", "bad"),
    "speak": ("others_about", "dumb_about", "alone_about", "could_about", "never_about"),
    "source": ("point", "address", "raw", "scale", "value"),
    "source_tip": ("point", "address", "raw", "scale", "value"), "chart_tip": ("high", "low", "both"), "chart_limit": ("high", "low", "both"),
    "change_alarm": ("alarm", "over"), "change_maintenance": ("begins", "ends"),
    "check": ("incidents", "crowded", "supplies", "cause", "kind", "trigger", "priority", "failure", "not_allowed"), "inspection": ("done", "due", "later"),
    "head": ("service", "level", "state", "target", "downtime", "incidents", "run", "scenario", "span", "result", "empty")}
# A browser for the pages: ACO_CHROME, or Chrome, Chromium or Edge where they usually are. Without one the browser test is skipped.
CHROME = os.environ.get("ACO_CHROME") or next(filter(None, map(shutil.which, (
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge"))), None) or next(
    (path for path in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                       r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe") if Path(path).exists()), None)
SINGLE = ("abnormal", "reached", "normal", "unknown", "failing", "at_risk", "departure", "arrival", "lost", "restarted",
          "speed_most", "speed_real", "speed_30", *PAGES[1:])


class Client:
    """Sends requests to the web interface like its pages."""

    def open(self, language="en", person="Li"):
        """language, person: with which the pages start."""
        self.web = Web(self.database, self.catalogue, execute, person, i18n.Translator(language))
        self.addCleanup(self.web.__exit__)
        self.addCleanup(self.web.server.shutdown)
        threading.Thread(target=functools.partial(self.web.server.serve_forever, poll_interval=0.02), daemon=True).start()

    def send(self, path, body=None, person="Li", language="en", **headers):
        """Status, headers and text of an answer. A header with the value None is left out."""
        connection = http.client.HTTPConnection("127.0.0.1", self.web.server.server_port, timeout=60)
        self.addCleanup(connection.close)
        sent = {"X-ACO-Key": self.web.key, "X-ACO-Person": urllib.parse.quote(person), "X-ACO-Language": language,
                **{name.replace("_", "-"): value for name, value in headers.items()}}
        connection.request("GET" if body is None else "POST", path, body if isinstance(body, (str, type(None))) else json.dumps(body),
                           {name: value for name, value in sent.items() if value is not None})
        answer = connection.getresponse()
        return answer.status, dict(answer.getheaders()), answer.read().decode()

    def get(self, name, person="Li", language="en", **values):
        status, _, text = self.send(f"/api/{name}?{urllib.parse.urlencode(values, doseq=True)}", person=person, language=language)
        self.assertEqual(status, 200, text)
        return json.loads(text)

    def post(self, name, person="Li", language="en", **values):
        status, _, text = self.send(f"/api/{name}", values, person, language)
        self.assertEqual(status, 200, text)
        return json.loads(text)

    def do(self, *arguments, **options):
        """The lines of a command, or why it was refused."""
        found = self.post("do", arguments=list(arguments), **options)
        return found if "refused" in found else [text for _, text in found["lines"]]

    def wait(self):
        limit = time.monotonic() + 60
        while self.web.runs.active():
            self.assertLess(time.monotonic(), limit)
            time.sleep(0.02)
        self.assertIsNone(self.web.runs.error)


class Requests(Client, Airport):
    def setUp(self):
        super().setUp()
        Airport.open(self)
        self.close_all()
        self.open()

    def test_only_this_computer_and_own_pages(self):
        port = self.web.server.server_port
        self.assertEqual(self.web.server.server_address[0], "127.0.0.1")
        for headers, status in (({}, 200), ({"Host": f"localhost:{port}"}, 200), ({"Origin": f"http://127.0.0.1:{port}"}, 200),
                                ({"Host": f"aco.example:{port}"}, 403), ({"Origin": "http://aco.example"}, 403),
                                ({"Origin": "null"}, 403), ({"Origin": f"https://127.0.0.1:{port + 1}"}, 403),
                                ({"X-ACO-Key": None}, 403), ({"X-ACO-Key": "wrong"}, 403)):
            for body in (None, {"arguments": ["messages"]}):
                path = "/api/people" if body is None else "/api/do"
                self.assertEqual(self.send(path, body, **headers)[0], status, headers)

    def test_model_of_the_airport(self):
        """The help page gets the types, how they are related, and an example whose relation the airport has."""
        path = self.catalogue / "types" / "lift.json"
        content = json.loads(path.read_text(encoding="utf-8"))
        content["fields"]["doors"] = {"kind": "number", "name": {"en": "doors", "zh-CN": "门数"}}
        path.write_text(json.dumps(content), encoding="utf-8")
        model, names = self.get("help")["model"], self.get("names")
        self.assertEqual(set(model["kinds"]), set(names["types"]))
        self.assertIn(["doors", "number", False, []], model["kinds"]["lift"]["fields"])  # new in the catalogue, without other changes
        self.assertTrue(model["kinds"]["lift"]["safety"] and model["kinds"]["room"]["place"])
        self.assertTrue(model["kinds"]["conveyor"]["runbooks"])
        self.assertIn(["conveyor", "LOCATED_IN", "area", 12], model["links"])
        example = model["example"]
        ends = [names["resources"][example[end]][1] for end in ("source", "target")]
        self.assertIn([ends[0], example["relation"], ends[1]], [link[:3] for link in model["links"]])
        self.assertTrue(example["fields"] and example["other"])

    def test_runbooks_and_cause_scoring(self):
        """The page of reviews shows each runbook with its steps, and help the values of the catalogue by which causes are scored."""
        path = self.catalogue / "analysis.json"
        settings = json.loads(path.read_text(encoding="utf-8"))
        settings["points"]["logs"], settings["confidence"]["lead"] = 0.12, 0.2
        path.write_text(json.dumps(settings), encoding="utf-8")
        with contextlib.closing(sqlite3.connect(self.database)) as connection, connection:
            content = (self.catalogue / "runbooks" / "undo-configuration.json").read_text(encoding="utf-8")
            connection.execute("INSERT INTO actions_runbook VALUES ('own-undo', ?, 'Li', '2026-12-01T00:00:00+00:00')", [content])
        self.open()
        page = self.get("reviews")
        found = {item["id"]: item for item in page["runbooks"]}
        self.assertEqual(set(found), {path.stem for path in (self.catalogue / "runbooks").iterdir()} | {"own-undo"})
        self.assertTrue(all(item["steps"] and item["tier"] for item in found.values()))
        self.assertEqual([name for name, item in found.items() if item["accepted"]], ["own-undo"])
        scoring = self.get("help")["scoring"]
        self.assertEqual((scoring["points"]["logs"], scoring["lead"], scoring["confirm"]), (0.12, 0.2, 0.85))
        self.assertEqual(self.get("help")["runbooks"], len(found))
        self.assertIn("refused", self.do("runbooks", "own-undo", "--remove", person="Qian"))
        self.assertNotIn("refused", self.do("runbooks", "own-undo", "--remove", person="Zhao"))
        self.assertNotIn("own-undo", [item["id"] for item in self.get("reviews")["runbooks"]])

    def test_attributes_of_a_resource(self):
        found = self.get("resource", id="mec:conveyor:cv-t3-004")
        self.assertIn(["length (m)", "24"], found["fields"])
        self.assertFalse(found["safety"])
        self.assertTrue(self.get("resource", id="mec:ups:it-a")["safety"])
        self.assertIsNone(self.get("resource", id="apt:room:server-room-a")["status"])  # a place has none

    def test_relations_around_a_resource(self):
        """Every relation is named from the resource itself; what is reached only through others is kept apart."""
        found = self.get("resource", id="mec:conveyor:cv-t3-004")
        self.assertIn(["mec:sorter:st-1", "feeds"], found["used"])
        self.assertIn(["apt:service:baggage-sorting", "serves"], found["used"])
        self.assertIn(["mec:sorter:st-1", "depends on"], found["needs"])
        self.assertIn(["mec:sorting-exit:01", ["mec:sorter:st-1"]], found["far"])
        self.assertEqual((len(found["used"]), len(found["far"])), (3, 6))
        door, access = (self.get("resource", id=name) for name in ("mec:door:east-1", "apt:service:staff-access"))
        self.assertIn(["apt:service:staff-access", "serves"], door["used"])
        self.assertIn(["mec:door:east-1", "is served by"], access["needs"])

    def test_unknown_and_wrong_requests(self):
        for path, body, status in (("/nothing", None, 404), ("/../server.py", None, 404), ("/%2e%2e/server.py", None, 404),
                                   ("/api/nothing", None, 404), ("/api/do", None, 404), ("/api/overview", {}, 404), ("/", {}, 405),
                                   ("/api/do", "{", 400), ("/api/do", "[1]", 400), ("/api/do", "x" * (server.LARGEST + 1), 413)):
            self.assertEqual(self.send(path, body)[0], status, path)
        for values in ({}, {"arguments": []}, {"arguments": "mode"}, {"arguments": ["load", "x"]}, {"arguments": ["serve"]},
                       {"arguments": ["review", 1]}, {"arguments": ["mode", "maybe"]}, {"arguments": ["mode", "--help"]},
                       {"arguments": ["messages", "--by", "Wang", "--db"]}, {"arguments": ["figures", "--export", "figures.md"]}):
            self.assertIn("refused", self.post("do", **values), values)
        self.assertIn("cannot run this", self.do("load", "x")["refused"][0])

    def test_person_and_place_cannot_be_given(self):
        self.assertIn("refused", self.do("mode", "act", "--by", "Li", person="Chen"))
        self.do("messages", "--db", str(self.folder / "other.db"))
        self.assertFalse((self.folder / "other.db").exists())

    def test_files(self):
        status, headers, page = self.send("/")
        self.assertEqual(status, 200)
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        self.assertNotIn("{{start}}", page)
        self.assertNotRegex(page, r"<script(?![^>]*\bsrc=\"/)")
        for path in server.PAGES.rglob("*"):
            if path.suffix in server.KINDS:
                name = path.relative_to(server.PAGES).as_posix()
                self.assertEqual(self.send(f"/{name}")[0], 200, name)
                if "vendor" not in path.parts:  # nothing is loaded from the internet
                    self.assertEqual(set(re.findall(r"https?://[^\s\"'`)]+", path.read_text(encoding="utf-8"))) - {"http://www.w3.org/1999/xhtml"}, set())
        scripts = "".join(path.read_text(encoding="utf-8") for path in server.PAGES.glob("*.js"))
        icons = set(re.findall(r"ic\('([a-z-]+)'\)", scripts))
        self.assertLessEqual(icons, {path.stem for path in (server.PAGES / "vendor/icons").glob("*.svg")})

    def test_start_text_cannot_end_the_attribute(self):
        with Web(self.database, self.catalogue, execute, "\"><script>alert(1)</script>", i18n.Translator("en")) as web:
            self.assertNotIn("<script>alert", web.server.first)
            with self.assertRaises(Refused):  # the port is in use
                Web(self.database, self.catalogue, execute, "Li", i18n.Translator("en"), web.server.server_port)

    def test_roles(self):
        self.assertEqual(self.get("people", person="")["people"][0]["name"], "Chen")
        for person in ("", "Nobody"):
            for name in (*PAGES, "state"):
                self.assertIn("refused", self.get(name, person=person), name)
            self.assertIn("refused", self.do("messages", person=person))
        for name in (*PAGES, "state"):
            self.assertNotIn("refused", self.get(name, person="Chen"), name)
        self.assertIn("Chen", self.do("mode", "act", person="Chen")["refused"][0])
        self.assertIn("refused", self.post("run", person="Chen", do="start", scenario="configuration-fault"))
        self.assertIn("refused", self.do("person", "--role=admin", "--", "Zhao", person="Zhao"))
        self.assertNotIn("refused", self.do("mode", "act"))
        self.assertEqual(self.get("people")["rights"]["duty-manager"], ["see"])

    def test_person_in_chinese(self):
        self.do("person", "--role=duty-manager", "--", "王芳")
        self.assertEqual(self.get("settings", person="王芳")["own"]["name"], "王芳")

    def test_own_language_and_view(self):
        self.send("/api/own", {"language": "zh-CN", "view": "business"})
        own = self.get("settings")["own"]
        self.assertEqual((own["language"], own["view"]), ("zh-CN", "business"))

    def test_owning_systems(self):
        """The pages get the systems in the order of the file, and the system of each resource."""
        systems = json.loads((self.catalogue / "systems.json").read_text(encoding="utf-8"))
        found = self.get("names", language="zh-CN")
        self.assertEqual(list(found["systems"].items()), [(name, title["zh-CN"]) for name, title in systems.items()])
        self.assertEqual({item[5] for item in found["resources"].values() if found["types"][item[1]][1] == "APT"}, {None})
        self.assertLessEqual({item[5] for item in found["resources"].values() if found["types"][item[1]][1] != "APT"}, set(systems))

    def test_wrong_plans_leave_the_names(self):
        found = self.get("names")
        self.assertEqual((found["plans"][0]["id"], found["plans_refused"]), ("airport", []))
        (self.catalogue / "plans.json").write_text('{"plans": [{"id": "x"}]}', encoding="utf-8")
        found = self.get("names")
        self.assertEqual(found["plans"], [])
        self.assertIn("plans.json", found["plans_refused"][0])
        self.assertIn("offset", found)

    def test_change_is_noticed(self):
        before = self.get("state")["change"]
        self.assertEqual(self.get("state")["change"], before)
        self.do("choices", "--priority=P0")
        self.assertNotEqual(self.get("state")["change"], before)

    def test_unexpected_error_goes_to_the_log(self):
        with mock.patch.object(self.web.views, "texts", side_effect=RuntimeError("broken")), \
                mock.patch("sys.stderr", new_callable=io.StringIO) as log:
            self.assertEqual(self.send("/api/texts")[0], 500)
        self.assertIn("GET /api/texts", log.getvalue())
        self.assertIn("RuntimeError: broken", log.getvalue())

    def test_service_manager_stops_it_like_ctrl_c(self):
        if threading.current_thread() is not threading.main_thread():
            self.skipTest("signals reach only the main thread")
        before = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, before)
        web = Web(self.database, self.catalogue, execute, "Li", i18n.Translator("en"))
        self.addCleanup(web.__exit__)
        threading.Timer(0.2, signal.raise_signal, (signal.SIGTERM,)).start()
        stuck = threading.Timer(10, web.server.shutdown)  # only if the signal did nothing
        stuck.start()
        begun = time.monotonic()
        web.run()
        stuck.cancel()
        self.assertLess(time.monotonic() - begun, 10)


class OnServer(Client, Airport):
    """ACO at a public address: every request needs a sign-in, and the person is the one signed in."""
    HOST = "aco.example"

    def setUp(self):
        super().setUp()
        Airport.open(self)
        self.close_all()
        self.web = Web(self.database, self.catalogue, execute, "Li", i18n.Translator("en"), public=public_address(f"https://{self.HOST}"))
        self.addCleanup(self.web.__exit__)
        self.addCleanup(self.web.server.shutdown)
        threading.Thread(target=functools.partial(self.web.server.serve_forever, poll_interval=0.02), daemon=True).start()
        with People(self.database) as people:
            for name in ("Li", "Zhao"):
                people.set_password(name, f"{name} password!", "Li")

    def call(self, path, body=None, token=None, **headers):
        """Status, cookie and answer, from the public address. A body makes it a change, from the own pages."""
        sent = {"Host": self.HOST, **({"Origin": f"https://{self.HOST}"} if body is not None else {}),
                **({"Cookie": f"{server.COOKIE}={token}"} if token else {}), **headers}
        status, answered, text = self.send(path, body, **sent)
        return status, answered.get("Set-Cookie", ""), json.loads(text) if text.startswith("{") else text

    def sign_in(self, name, password=None, **headers):
        status, cookie, found = self.call("/api/signin", {"name": name, "password": password or f"{name} password!"}, **headers)
        token = re.search(rf"{server.COOKIE}=([^;]*)", cookie)
        return token and token.group(1), found

    def test_only_the_public_address(self):
        for headers, status in (({}, 401), ({"Host": f"127.0.0.1:{self.web.server.server_port}"}, 403), ({"Host": "other.example"}, 403),
                                ({"Origin": "http://aco.example"}, 403), ({"Origin": "https://other.example"}, 403)):
            self.assertEqual(self.call("/api/overview", **headers)[0], status, headers)
        self.assertEqual(self.call("/")[0], 200)
        self.assertIn("max-age", self.send("/", Host=self.HOST)[1]["Strict-Transport-Security"])

    def test_nothing_without_a_sign_in(self):
        self.assertTrue(self.call("/api/texts")[2]["can_sign_in"])
        with People(self.database) as people:
            people.store.db.execute("UPDATE people_person SET password = NULL")
        self.assertFalse(self.call("/api/texts")[2]["can_sign_in"])  # the sign-in page then says how the first admin is made
        for name in ("people", "overview", "names", "state", "settings"):
            status, _, found = self.call(f"/api/{name}")
            self.assertEqual((status, found.get("signin")), (401, True), name)
        self.assertEqual(self.call("/api/do", {"arguments": ["mode", "act"]})[0], 401)
        self.assertEqual(self.call("/api/overview", token="made-up")[0], 401)

    def test_sign_in_and_out(self):
        self.assertEqual(self.sign_in("Li", "wrong password")[1]["refused"], ["Name or password is wrong."])
        self.assertIsNone(self.sign_in("Chen", "no password yet")[0])  # a person without a password cannot sign in
        status, cookie, _ = self.call("/api/signin", {"name": "Li", "password": "Li password!"})
        for part in ("HttpOnly", "SameSite=Strict", "Secure"):
            self.assertIn(part, cookie)
        token = self.sign_in("Li")[0]
        self.assertEqual(self.call("/api/session", token=token)[2], {"person": "Li", "must_change": False})
        self.assertEqual(self.call("/api/settings", token=token)[2]["own"]["name"], "Li")
        self.assertIn("Max-Age=0", self.call("/api/signout", {}, token=token)[1])
        self.assertEqual(self.call("/api/overview", token=token)[0], 401)

    def test_the_name_sent_by_the_page_counts_for_nothing(self):
        token = self.sign_in("Zhao")[0]
        status, _, found = self.call("/api/do", {"arguments": ["mode", "act"]}, token=token, X_ACO_Person="Li")
        self.assertIn("Zhao", found["refused"][0])
        self.assertEqual(self.call("/api/settings", token=token, X_ACO_Person="Li")[2]["own"]["name"], "Zhao")

    def test_sign_ins_end(self):
        zhao, li = self.sign_in("Zhao")[0], self.sign_in("Li")[0]
        self.assertNotIn("refused", self.call("/api/do", {"arguments": ["person", "--role=engineer", "--", "Zhao"]}, token=li)[2])
        self.assertEqual(self.call("/api/overview", token=zhao)[0], 401)  # a new role, a new sign-in
        with People(self.database) as people:
            people.store.db.execute("UPDATE people_session SET used = used - 13 * 3600")
        self.assertEqual(self.call("/api/overview", token=li)[0], 401)  # 12 hours without use

    def test_guessing(self):
        for _ in range(5):
            self.sign_in("Li", "a guess at it")
        found = self.sign_in("Li")
        self.assertIsNone(found[0])
        self.assertIn("15 minutes", found[1]["refused"][0])
        self.assertIsNotNone(self.sign_in("Zhao", X_Forwarded_For="203.0.113.9")[0])  # only from this computer: ignored
        with People(self.database) as people:
            self.assertEqual(len([item for item in people.signins() if not item["ok"]]), 6)

    def test_reset_and_one_time_password(self):
        li = self.sign_in("Li")[0]
        self.assertIn("refused", self.call("/api/reset", {"name": "Li"}, token=self.sign_in("Zhao")[0])[2])
        found = self.call("/api/reset", {"name": "Zhao"}, token=li)[2]
        self.assertEqual(found["name"], "Zhao")
        self.assertIsNone(self.sign_in("Zhao")[0])  # the old one no longer
        token, answer = self.sign_in("Zhao", found["password"])
        self.assertTrue(answer["must_change"])
        self.assertTrue(self.call("/api/overview", token=token)[2]["must_change"])
        self.assertIn("10 to 200", self.call("/api/password", {"old": found["password"], "new": "short"}, token=token)[2]["refused"][0])
        status, cookie, answer = self.call("/api/password", {"old": found["password"], "new": "Zhao's own password"}, token=token)
        self.assertFalse(answer["must_change"])
        token = re.search(rf"{server.COOKIE}=([^;]*)", cookie).group(1)
        self.assertEqual(self.call("/api/overview", token=token)[0], 200)
        code, output, _ = self.run_aco("password", "Zhao", "--one-time", "--by", "Li")
        self.assertEqual(code, 0)
        self.assertIn("One-time password for Zhao", output)
        self.assertNotEqual(self.run_aco("password", "Li", "--one-time", "--by", "Zhao")[0], 0)

    def test_public_address(self):
        self.assertEqual(public_address("https://ACO.example:8443/").url, "https://aco.example:8443")
        for wrong in ("aco.example", "ftp://aco.example", "https://aco.example/aco", "https://user@aco.example", ""):
            with self.assertRaises(Refused):
                public_address(wrong)


class Texts(Case):
    def test_every_text_exists_and_is_used(self):
        scripts = "".join(path.read_text(encoding="utf-8") for path in server.PAGES.glob("*.js"))
        wanted = {one or other for one, other in KEYS.findall(scripts)} | set(SINGLE) | \
            {f"{family}_{name}" for family, names in FAMILIES.items() for name in names}
        python = "".join(path.read_text(encoding="utf-8") for path in server.PAGES.parent.glob("*.py"))
        here = set(i18n.Translator("en").texts("web"))
        known = {key.removeprefix("web.") for key in here}
        self.assertEqual(wanted - known, set())
        started = {key for key in known if re.search(rf"web\.{key}\b", python) or re.match("(cause|usual|limit)_", key)}
        rest = {key for key in known - wanted - started if not key.endswith("_one") and f"'{key}'" not in scripts}
        self.assertEqual(rest, set())

    def test_every_mark_has_an_explanation_and_a_topic(self):
        """The ⓘ marks: each place has its explanation in every language and a topic; every explanation belongs to a place."""
        parts = (server.PAGES / "parts.js").read_text(encoding="utf-8")
        places = dict(re.findall(r"(\w+): '(\w+)'", re.search(r"export const HELP = \{(.*?)\n\}", parts, re.S)[1]))
        topics = ["start", *re.findall(r"'(\w+)'", re.search(r"export const HELP_GROUPS = \{(.*?)\n\}", parts, re.S)[1])]
        scripts = "".join(path.read_text(encoding="utf-8") for path in server.PAGES.glob("*.js"))
        used = set(re.findall(r"cardOf\('(\w+)'", scripts)) | set(re.findall(r"hint\('(\w+)'\)", scripts)) \
            | set(re.findall(r"help: '(\w+)'", scripts)) | set(re.findall(r"false, '(\w+)'\)", scripts)) \
            | {key for pair in re.findall(r"cardOf\(\w+ \? '(\w+)' : '(\w+)'", scripts) for key in pair}
        self.assertEqual(used - set(places), set())  # every mark in the pages has a place
        self.assertEqual(set(places.values()) - set(topics), set())
        for language in i18n.offered():
            texts = i18n.Translator(language).texts("explain")
            tips = {key.split(".")[2] for key in texts if key.startswith("explain.tip.")}
            self.assertEqual(tips, set(places), language)  # no place without a text, no text without a place
            for topic in topics:
                self.assertTrue(texts.get(f"explain.topic.{topic}.title") and texts.get(f"explain.topic.{topic}.text"), (language, topic))
            terms = {key.split(".")[2] for key in texts if key.startswith("explain.term.")}
            self.assertGreaterEqual(len(terms), 20)
            self.assertTrue(all(texts.get(f"explain.term.{term}.name") and texts.get(f"explain.term.{term}.text") for term in terms))

    def test_every_kind_has_a_place_on_the_overview(self):
        """The overview orders kinds as the airport is built; a new type of the catalogue has to be placed there.
        Places and airport services are not on it."""
        listed = re.findall(r"'([\w-]+)'", re.search(r"const KINDS = \[(.*?)\]", (server.PAGES / "pages.js").read_text(encoding="utf-8"), re.S)[1])
        kinds = {path.stem for path in (CATALOGUE / "types").glob("*.json")
                 if json.loads(path.read_text(encoding="utf-8"))["domain"] != "APT"}
        self.assertEqual(set(listed), kinds)
        self.assertEqual(len(listed), len(set(listed)))

    def test_kinds_on_the_business_plan_exist(self):
        code = (server.PAGES / "pages.js").read_text(encoding="utf-8")
        shown = set(re.findall(r"'([\w-]+)'", re.search(r"const PUBLIC = \[(.*?)\]", code, re.S)[1]))
        self.assertLessEqual(shown, {path.stem for path in (CATALOGUE / "types").glob("*.json")})
        self.assertIn("display", shown)
        self.assertFalse(shown & {"camera", "access-point", "controller", "switch"})

    def test_decisions_need_the_rights_that_the_areas_check(self):
        """The help page lists who may decide what: the same rights as the areas check, for commands that the pages offer."""
        code = "".join(path.read_text(encoding="utf-8") for path in (server.PAGES.parent.parent).rglob("*.py"))
        checked = {command: right for right, command in re.findall(r'need\([^,()]+, "(\w+)", "([\w-]+)"', code)}
        checked |= {command: "work" for command in re.findall(r'_decided_by\([^,()]+, [^,()]+, "([\w-]+)"\)', code)}
        self.assertEqual({command: right for command, _, right in views.DECISIONS if command in checked},
                         {command: checked[command] for command, _, _ in views.DECISIONS if command in checked})
        self.assertLessEqual({command for command, _, _ in views.DECISIONS} - {"run"}, set(CHANGES))
        self.assertLessEqual({command for command, _, _ in views.DECISIONS}, set(checked))

    def test_lists_of_commands_do_not_overlap(self):
        self.assertFalse({"load", "serve", "run", "continue", "learn", "measure", "receive", "expire"} & {*CHANGES, *READS})
        self.assertLessEqual(set(EXPORTS), set(READS))


class Plans(Case):
    VIRTUAL = {"service", "vm", "application", "database", "message-service", "gateway", "overview"}

    def setUp(self):
        super().setUp()
        self.resources = {item["id"]: item for path in (CATALOGUE / "airport").glob("*.json")
                          for item in json.loads(path.read_text(encoding="utf-8")).get("resources", [])}

    def test_every_place_and_device_is_drawn_and_every_plan_reached(self):
        plans = read_plans(CATALOGUE, self.resources, i18n.Translator("zh-CN"))
        drawn = {shape["r"] for item in plans for shape in item["shapes"] if "r" in shape}
        self.assertEqual({name for name in self.resources if name.split(":")[1] not in self.VIRTUAL} - drawn, set())
        self.assertEqual(plans[0]["title"], "机场")
        reached, todo = set(), [plans[0]["id"]]
        while todo:
            reached.add(here := todo.pop())
            todo += [shape["plan"] for item in plans if item["id"] == here for shape in item["shapes"]
                     if shape.get("plan") not in (None, *reached)]
        self.assertEqual(reached, {item["id"] for item in plans})

    def test_without_file_or_resources(self):
        self.assertEqual(read_plans(self.catalogue, self.resources, i18n.Translator("en")), [])
        kept = {name: item for name, item in self.resources.items() if not name.startswith(("apt:area:east-pier", "it:"))}
        plans = {item["id"]: item for item in read_plans(CATALOGUE, kept, i18n.Translator("en"))}
        self.assertNotIn("east-pier", plans)
        self.assertEqual([shape.get("r") for shape in plans["server-room-a"]["shapes"]], [None, "mec:ups:it-a", "mec:fire-panel:server-room-a", "mec:climate-sensor:server-room-a"])
        self.assertTrue(all(shape.get("plan") != "east-pier" for item in plans.values() for shape in item["shapes"]))

    def test_wrong_file_is_refused(self):
        for content in ("{", '{"plans": []}', '{"plans": [{"id": "x", "size": [1, 1], "shapes": []}]}',
                        '{"plans": [{"id": "x", "location": "a", "size": [1, 1], "shapes": [{"r": "a", "box": [0, 0, 1]}]}]}',
                        '{"plans": [{"id": "x", "location": "a", "size": [1, 1], "shapes": [{"dot": [0, 0], "plan": "y"}]}]}',
                        '{"plans": [{"id": "x", "location": "a", "size": [1, 1], "shapes": [{"dot": [0, 0], "look": 5}]}]}',
                        '{"plans": [{"id": "x", "location": "a", "size": [1, 1], "shapes": [{"dot": [0, 0], "mark": "a text that is far too long to paint"}]}]}'):
            (self.catalogue / "plans.json").write_text(content, encoding="utf-8")
            with self.subTest(content), self.assertRaises(Refused):
                read_plans(self.catalogue, self.resources, i18n.Translator("en"))


class Work(Client, WithModel):
    """An incident from its start to the lesson, only with requests."""

    def setUp(self):
        super().setUp()
        self.close_all()
        Client.open(self)

    def open(self, *arguments):
        WithModel.open(self, *arguments)

    def begin(self, scenario="configuration-fault", **options):
        found = self.post("run", do="start", scenario=scenario, speed=0, **options)
        self.assertNotIn("refused", found)
        self.wait()

    def test_every_scenario_is_explained(self):
        """Its page knows when a run of the scenario has ended: before, the cause stays closed."""
        found = self.get("simulation")
        self.assertEqual(set(found["stories"]), {name for _, items in found["scenarios"] for name, _ in items})
        self.begin("apoc-old-data")
        self.assertFalse(self.get("simulation")["stories"]["apoc-old-data"]["ended"])
        self.post("run", do="continue", run=1, speed=0)
        self.wait()
        story = self.get("simulation")["stories"]["apoc-old-data"]
        self.assertEqual((story["ended"], [event["at"] for event in story["events"]]), (True, ["2026-12-12T00:10:00Z"]))
        self.assertTrue(story["about"] and story["answer"])

    def test_from_start_to_lesson(self):
        self.assertIsNone(self.get("overview")["run"])
        self.assertFalse(self.get("state")["ran"])
        self.begin()
        self.assertTrue(self.get("state")["ran"])
        shown = self.get("overview")
        self.assertEqual(shown["run"]["state"], "waiting")
        self.assertEqual({(item["incident"], item["state"]) for item in shown["acted"]}, {(1, "rehearsed")})
        self.assertEqual([item["incident"] for item in shown["waiting"]], [1])
        chart = shown["chart"]  # the gate chart: six hours from two hours before now, and moved within the flight plan
        length = moments.parse(chart["until"]) - moments.parse(chart["since"])
        self.assertEqual((chart["from"], chart["span"], length.total_seconds()), (0, 360, 21600))
        self.assertEqual(len(chart["traffic"]), 24)  # passengers in each quarter hour of the chart
        self.assertTrue(any(slot["departures"] + slot["arrivals"] for slot in chart["traffic"]))
        earliest = self.get("overview", chart_from=-10**9, chart_span=1440)["chart"]
        self.assertEqual(earliest["span"], 1440)
        self.assertLess(earliest["since"], chart["since"])
        self.assertEqual(self.get("overview", chart_from=-2 * 10**9, chart_span=1440)["chart"]["since"], earliest["since"])  # the plan's start
        self.assertEqual(self.get("overview", chart_span=7, chart_from="x")["chart"]["span"], 360)  # what it cannot show
        blocked = self.get("incident", number=1)["blocked"]["close"]  # said before anyone tries to close it
        self.assertIn("still has active alerts", blocked["texts"][0])
        self.assertIn(DATABASE, blocked["resources"])
        self.assertEqual(shown["states"][DATABASE], "abnormal")
        self.assertEqual(shown["states"]["it:display:east-01"], "unknown")  # it sends no data
        self.assertEqual(shown["states"]["it:host:a-01"], "normal")
        incident = self.get("incident", number=1)
        self.assertEqual([step["state"] for step in incident["steps"]], ["done", "done", "done", "now", "none", "none", "none", "none"])
        self.assertEqual(incident["steps"][-1]["text"], "Not done yet")  # a missing step is named
        chart = incident["charts"][0]
        self.assertTrue(chart["change"] and chart["high"] and chart["limit"])
        number = str(self.get("incident", number=1)["actions"][0]["number"])
        self.assertIn("refused", self.do("approve", number, person="Qian"))
        self.assertIn("refused", self.do("approve", number, person="Chen"))
        self.do("take", "1", person="Zhao")
        self.assertEqual(self.get("incident", number=1)["taken_by"], "Zhao")
        self.assertNotIn("refused", self.do("confirm-cause", "1", DATABASE, person="Zhao"))
        self.assertNotIn("refused", self.do("approve", number, person="Zhao"))
        self.assertNotIn("refused", self.post("run", do="continue", run=1, speed=0))
        self.wait()
        incident = self.get("incident", number=1)
        self.assertEqual([step["state"] for step in incident["steps"]][:6], ["done"] * 6)
        self.assertEqual(incident["state"], "closed")
        self.assertIsNotNone(incident["review"])
        times = [item["at"] for item in incident["timeline"]]
        self.assertEqual(times, sorted(times))
        self.assertEqual({item["group"] for item in incident["timeline"]}, {"change", "alert", "log", "incident", "action", "review"})
        # 12 alerts of 5 resources: those of one resource that began together share a line
        self.assertEqual(len([item for item in incident["timeline"] if item["group"] == "alert"]), 5)
        # lessons (failure modes) on the reviews page; the work that the review proposes on the supervisor page
        self.assertEqual(self.get("reviews")["reviews"][0]["incident"], 1)
        review = self.get("review", number=1)
        self.assertTrue(review["records"] and all(item["type"] == "failure_mode" for item in review["records"]))
        self.assertEqual(self.get("reviews")["reviews"][0]["to_decide"], 1)
        self.assertIn("reference case to decide", incident["steps"][6]["text"])  # each under its own step
        self.assertIn("to approve", incident["steps"][7]["text"])
        self.assertNotIn("refused", self.do("accept", str(review["records"][0]["number"]), person="Zhao"))
        self.assertEqual((self.get("review", number=1)["follow_ups"], self.get("reviews")["reviews"][0]["reference"]), ([], True))
        proposed = self.get("supervisor")["proposals"]
        self.assertTrue(proposed and all(item["type"] != "failure_mode" for item in proposed))
        self.assertNotIn("refused", self.do("accept", str(proposed[0]["number"]), "--owner=Zhao", person="Zhao"))
        self.assertEqual(self.get("engineer")["follow_ups"][0]["owner"], "Zhao")
        # Work of the LLM waits in the same list; its report stands with the review of its incident at once.
        with contextlib.closing(sqlite3.connect(self.database)) as connection, connection:
            for kind, content in (("lesson", {"kind": "drill", "incidents": [1], "text": {"en": "Practise it", "zh-CN": "演练"}, "reasons": []}),
                                  ("report", {"view": "business", "incident": 1, "since": None, "parts": {}, "figures": {}})):
                connection.execute("INSERT INTO assistant_draft (use, kind, content) VALUES (1, ?, ?)", (kind, json.dumps(content)))
        found = self.get("supervisor")["proposals"]
        work, others, report = found[0], found[1:], self.get("review", number=1)["reports"][0]
        self.assertEqual((work["text"], report["view"]), ("Practise it", "business"))
        self.assertNotIn("refused", self.do("accept-draft", str(work["draft"]), "--owner=Chen", person="Zhao"))
        self.assertIn("refused", self.do("accept-draft", str(report["draft"]), person="Zhao"))
        self.assertEqual((self.get("supervisor")["proposals"], len(self.get("review", number=1)["reports"])), (others, 1))
        self.assertEqual(self.get("engineer")["follow_ups"][0]["owner"], "Chen")
        self.assertNotIn("follow_ups", self.get("reviews"))
        steps = self.get("incident", number=1)["steps"]
        self.assertEqual((steps[6]["state"], steps[6]["text"], steps[7]["state"]), ("done", "Kept as reference case", "now"))
        self.assertIn("2 open", steps[7]["text"])

        # What the commands say and what the pages show is the same.
        services = json.loads(self.run_aco("services", "--json", "--by", "Li")[1])
        shown = self.get("overview")["availability"]
        self.assertEqual({item["service"]: item["used"] for item in services if item["measured"]}, {name: item["used"] for name, item in shown.items()})
        for command in ("figures", "services", "condition"):
            output = self.run_aco(command, "--by", "Li", "--lang", "en")[1]
            if command in READS:
                self.assertEqual("\n".join("  " * level + text for level, text in self.get("show", arguments=[command])["lines"]), output.rstrip("\n"))

        # Documents: for every role, with the source, the time and the statement about simulated data.
        status, headers, text = self.send("/api/export?arguments=review&arguments=1", person="Chen")
        self.assertEqual(status, 200)
        self.assertIn("aco-review-1.html", headers["Content-Disposition"])
        for part in ("All data in this document is simulated.", "by Chen", "aco review 1", "waits for a decision"):
            self.assertIn(part, text)
        self.assertNotRegex(text, r"<script|src=|https?://")

    def test_roles_the_highest_first(self):
        found = self.get("settings")
        order = ["admin", "duty-manager", "supervisor", "engineer", "viewer"]
        self.assertEqual([role for role, _ in found["roles"]], order)
        self.assertEqual([item["name"] for item in found["people"]], ["Li", "Wang", "Chen", "Sun", "Zhao", "Qian"])
        for name in ("Tech 10", "tech 2", "Tech 1"):
            self.run_aco("person", name, "--role", "engineer", "--by", "Li")
        self.assertEqual([item["name"] for item in self.get("settings", person="Li")["people"]][-4:], ["Qian", "Tech 1", "tech 2", "Tech 10"])

    def test_unread_messages(self):
        """The state tells each person how many messages wait; reading them with the command clears the count."""
        self.assertEqual(self.get("state")["unread"], 0)
        self.begin()
        self.assertEqual(self.get("state")["unread"], 0)  # an admin and a duty manager are not told
        count = self.get("state", person="Zhao")["unread"]
        self.assertGreater(count, 0)
        self.assertEqual(sum(item["unread"] for item in self.get("settings", person="Zhao")["messages"]), count)
        self.assertEqual(self.get("state", person="Chen")["unread"], 0)
        self.assertNotIn("refused", self.do("messages", person="Zhao"))
        self.assertEqual((self.get("state", person="Zhao")["unread"], any(item["unread"] for item in self.get("settings", person="Zhao")["messages"])), (0, False))

    def test_cause_to_confirm(self):
        """The run stops for an unknown cause; the pages show the calculated one until somebody confirms a cause."""
        self.do("mode", "act")
        self.begin(self.unknown(), ask_cause=True)
        run = self.get("overview")["run"]
        self.assertEqual((run["state"], run["actions"], len(run["asks"])), ("waiting", 0, 1))
        ask, = run["asks"]
        number = str(ask["number"])
        found = self.get("incident", number=number)["suggestion"]
        self.assertEqual({"number": ask["number"], **found}, ask)
        self.assertIn("Calculated cause", found["text"])
        self.assertIn(found["text"], self.run_aco("incident", number, "--view", "technical", "--by", "Li", "--lang", "en")[1])
        self.assertNotIn("refused", self.do("confirm-cause", number, found["cause"], person="Zhao"))
        shown = self.get("incident", number=number)
        self.assertEqual((shown["suggestion"], shown["run"]["asks"]), (None, []))
        self.assertNotIn("refused", self.post("run", do="continue", run=run["number"], speed=0))
        self.wait()

    def test_check_on_site(self):
        """Supervisor sends an engineer; the run goes on, stops for the result, and the engineer states it."""
        self.do("mode", "act")
        self.begin(self.unknown(), ask_cause=True)
        cause, = self.get("supervisor")["causes"]
        self.assertIn("refused", self.do("check-cause", str(cause["number"]), person="Chen"))
        self.assertNotIn("refused", self.do("check-cause", str(cause["number"]), cause["suggestion"]["cause"], person="Zhao"))
        run = self.get("supervisor")["run"]
        self.assertEqual((run["asks"], [item["late"] for item in run["checks"]]), ([], [False]))
        self.assertEqual(run["paused_for"], ["cause", cause["number"]])
        for language in ("en", "zh-CN"):  # the timeline names what is checked
            self.assertIn(self.get("names", language=language)["resources"][cause["suggestion"]["cause"]][0],
                          " ".join(item["text"] for item in self.get("incident", language=language, number=cause["number"])["timeline"]))
        self.post("run", do="continue", run=run["number"], speed=0)
        self.wait()
        found = self.get("engineer")
        order, = found["orders"]  # the work order to look for the cause became the check
        self.assertEqual((found["run"]["checks"][0]["late"], order["check"]["waits"], order["must_find"]), (True, True, False))
        self.assertEqual(found["run"]["paused_for"], ["check", order["number"]])
        self.assertNotIn(cause["suggestion"]["cause"], order["check"]["others"])
        self.assertIn("refused", self.do("finish", str(order["number"]), "--note=seen", person="Qian"))
        self.assertNotIn("refused", self.do("finish", str(order["number"]), "--note=seen", "--cause=right", person="Qian"))
        self.assertEqual((self.get("supervisor")["causes"], self.get("supervisor")["run"]["checks"]), ([], []))

    def test_two_approvals_and_every_refusal(self):
        self.begin()
        number = str(self.get("incident", number=1)["actions"][0]["number"])
        with mock.patch("aco.actions.service.Actions._needed_now", lambda *_: 2):
            self.assertNotIn("refused", self.do("approve", number, person="Zhao"))
            shown = self.get("incident", number=1, person="Zhao")["actions"][0]
            self.assertEqual((shown["waits"], shown["approvals"]), (True, ["Zhao"]))
            self.assertIn("Zhao", shown["against"])  # the same person cannot approve twice
            self.assertIn("refused", self.do("approve", number, person="Zhao"))
            self.assertIsNone(self.get("incident", number=1, person="Sun")["actions"][0]["against"])
            self.assertNotIn("refused", self.do("approve", number, person="Sun"))
        self.assertNotIn("refused", self.do("reject", number, "--reason=too late", person="Zhao"))
        self.assertIn("refused", self.do("approve", number, person="Zhao"))
        self.assertIn("refused", self.do("confirm-cause", "1", "it:host:nothing", person="Zhao"))
        self.assertIn("refused", self.get("incident", number=99))
        self.assertIn("refused", self.get("incident", number="x"))
        self.assertIn("refused", self.get("overview", run=7))
        self.assertIn("refused", self.get("resource", id="it:host:nothing"))

    def test_escalated_to_the_duty_manager(self):
        """The pages say what was escalated, so that they offer it to a duty manager."""
        self.do("mode", "advice")
        self.begin("load-peak")
        run = self.get("overview", person="Chen")["run"]
        self.assertFalse(run["escalated"] or self.get("incident", number=1, person="Chen")["escalated"])
        self.assertIn("refused", self.do("take", "1", person="Chen"))
        with contextlib.closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("UPDATE incidents_incident SET escalated = 2 WHERE number = 1")
        found = self.get("incident", number=1, person="Chen")
        self.assertTrue(found["escalated"] and all(item["escalated"] for item in found["orders"]))
        self.assertTrue(self.get("overview", person="Chen")["run"]["escalated"])
        # A viewer sees it all the same, and may do nothing about it.
        self.do("person", "--role=viewer", "--", "Gao")
        for name in ("overview", "supervisor", "engineer", "reviews", "simulation", "settings", "wall", "help"):
            self.assertNotIn("refused", self.get(name, person="Gao"), name)
        for request in (("take", "1"), ("confirm-cause", "1", DATABASE), ("close", "1"), ("explain", "1"), ("finish", "1", "--note=x"), ("mode", "act")):
            self.assertIn("refused", self.do(*request, person="Gao"), request)
        self.assertIn("refused", self.post("run", person="Gao", do="start", scenario="quiet-night"))
        self.assertEqual(self.get("state", person="Gao")["unread"], 0)
        self.assertNotIn("refused", self.do("choices", "--priority=P0", person="Gao"))
        self.assertNotIn("refused", self.do("take", "1", person="Chen"))
        self.assertEqual(self.get("incident", number=1)["taken_by"], "Chen")
        self.assertNotIn("refused", self.do("close", "1"))  # an admin may do everything

    def test_note_and_original_records(self):
        fault = {"fault": "own", "target": DATABASE, "at_minute": 10, "minutes": 10}
        self.fault(DATABASE, metrics={"connections_used": {"to": 200}}, logs=[{"every_s": 10, "level": "error", "text": "数据库连接已用尽 <b>"}])
        self.begin(self.scenario(changes=[], faults=[{**fault, "spread": False}]))
        numbers = [item["number"] for item in self.get("supervisor")["incidents"] if item["state"] == "open"]
        self.assertTrue(numbers)
        number = str(numbers[0])
        self.assertNotIn("refused", self.do("close", number, "--note=- 已检查 <i>both</i> lines", person="Zhao"))
        timeline = self.get("incident", number=number)["timeline"]
        originals = [item["original"] for item in timeline if item.get("original")]
        self.assertIn("数据库连接已用尽 <b>", originals)  # an English reader sees the Chinese entry as it was written
        self.assertIn("- 已检查 <i>both</i> lines", originals)
        self.assertIn("- 已检查 <i>both</i> lines", self.run_aco("incident", number, "--by", "Li", "--lang", "en")[1])
        text = self.send(f"/api/export?arguments=review&arguments={number}")[2]
        self.assertNotIn("<i>both", text)

    def test_every_page_in_both_languages(self):
        self.begin()
        for language in ("en", "zh-CN"):
            for name, values in (*((name, {}) for name in PAGES), ("incident", {"number": 1}), ("resource", {"id": DATABASE}),
                                 ("resource", {"id": "it:display:east-01"})):
                text = json.dumps(self.get(name, language=language, **values), ensure_ascii=False)
                self.assertNotIn("refused", text[:12], name)
                self.assertNotRegex(text, r"\"(web|action|cause|review|event|prevention)\.\w+\"", name)
        self.assertEqual(self.get("resource", id="it:display:east-01")["charts"], [])
        self.assertEqual(self.get("names", language="zh-CN")["resources"][GATEWAY][0], "航班信息网关")

    def test_speeds_second_run_and_end(self):
        for value in ({"do": "start", "speed": 7, "scenario": "configuration-fault"}, {"do": "jump"}, {"do": "start", "scenario": "nothing"},
                      {"do": "start", "scenario": "configuration-fault", "seed": "1"}, {"do": "continue"}):
            self.assertIn("refused", self.post("run", **value), value)
        self.post("run", do="start", scenario="configuration-fault", speed=1)
        self.assertEqual(self.get("state")["run"], {"active": True, "speed": 1, "error": None})
        self.assertIn("already active", self.post("run", do="start", scenario="configuration-fault")["refused"][0])
        at = self.get("overview")["run"]["at"]
        self.post("run", do="speed", speed=30)
        limit = time.monotonic() + 30
        while self.get("overview")["run"]["at"] <= at:
            self.assertLess(time.monotonic(), limit)
            time.sleep(0.1)
        self.post("run", do="stop")
        self.assertFalse(self.get("state")["run"]["active"])
        self.assertEqual(self.get("simulation")["runs"][0]["state"], "stopped")
        self.post("run", do="start", scenario="configuration-fault", speed=1)
        self.web.server.shutdown()
        self.web.__exit__()  # ACO is closed during a run
        self.assertFalse(self.web.runs.active())
        self.open()
        self.assertEqual(self.simulation.runs()[-1]["state"], "stopped")

    def test_failed_run_is_shown(self):
        with mock.patch("aco.incidents.service.Incidents.analyse", side_effect=ValueError("broken"), create=True), \
                mock.patch("aco.simulation.service.Simulation._steps", side_effect=ValueError("broken")), \
                mock.patch("sys.stderr", new_callable=io.StringIO) as log:
            self.post("run", do="start", scenario="configuration-fault", speed=0)
            limit = time.monotonic() + 30
            while self.web.runs.active() and time.monotonic() < limit:
                time.sleep(0.02)
        self.assertEqual(self.get("state")["run"]["error"], "ValueError: broken")
        self.assertIn("run\nTraceback", log.getvalue())

    def test_model_only_suggests(self):
        self.begin()
        with mock.patch.dict("os.environ", {"ACO_LLM_API_KEY": "sk-test-5f2c"}):
            self.do("assistant", "--on")
            self.assertTrue(self.get("incident", number=1)["assistant"])
            self.answers(self.cause())
            self.assertIn("Connections were refused.", " ".join(self.do("explain", "1", person="Zhao")))
            use = self.get("incident", number=1)["llm"]["explain"]
            self.assertTrue(use["answered"])
            self.assertNotIn("refused", self.do("judge", "1", "--right", person="Zhao"))
            self.assertEqual((use["number"], use["person"]), (1, "Zhao"))
            self.assertIn("refused", self.do("suggest", "1", person="Chen"))

    def test_aco_asks_the_model_in_act_mode(self):
        """Beside the run, without a person; the answer stands with the incident, the decision and what ACO did."""
        self.do("mode", "act")
        self.answers(self.cause(GATEWAY, "degraded", "It answers late.", "alert"))
        self.begin(self.unknown())
        limit = time.monotonic() + 60
        while self.web.helper.thread.is_alive():
            self.assertLess(time.monotonic(), limit)
            time.sleep(0.02)
        self.assertIsNone(self.get("state")["asking"])
        said = self.get("incident", number=1)["llm"]["explain"]
        self.assertEqual((said["own"], said["answered"], said["cause"], [item["text"] for item in said["supports"]]),
                         (True, True, GATEWAY, ["It answers late."]))
        self.assertEqual([item["incident"] for item in self.get("overview")["asked"]], [1])
        self.assertEqual(self.get("supervisor")["causes"][0]["llm"]["number"], said["number"])
        self.assertEqual([item["own"] for item in self.get("agent", person="Chen")["uses"]], [True])

    def test_proposals_of_the_llm(self):
        self.begin()
        draft = json.loads((self.catalogue / "runbooks/undo-configuration.json").read_text(encoding="utf-8")) | {"tier": "T2"}
        for name in ("own-undo", "other-undo"):
            self.answers(lambda records, name=name: {"runbook": "", "targets": [], "reasons": [said("Connections were refused.", of(records, "log"))],
                                                     "draft_name": name, "draft": json.dumps(draft), "need": []})
            self.assertNotIn("refused", self.do("suggest", "1", person="Zhao"))
        second, first = self.get("reviews")["drafted"]
        self.assertEqual((first["incident"], first["runbook"]["id"], first["runbook"]["steps"]), (1, "own-undo", ["Set [setting] back to [value before]"]))
        self.assertIn("refused", self.do("accept-draft", str(first["draft"]), person="Qian"))
        self.assertNotIn("refused", self.do("accept-draft", str(first["draft"]), person="Zhao"))
        self.assertNotIn("refused", self.do("decline-draft", str(second["draft"]), "--reason=The same again", person="Zhao"))
        self.assertEqual(self.get("reviews")["drafted"], [])
        self.assertIn("own-undo", [item["id"] for item in self.get("reviews")["runbooks"]])

    def test_agent(self):
        """Anybody may ask; each person sees the own questions and those of ACO."""
        self.begin()
        self.answers({"english": [], "chinese": []}, lambda records: {
            "need": [], "statements": [{"text": "Incident 1 is open.", "sources": [records[0]["number"]]}]})
        self.assertIn("Incident 1 is open.", " ".join(self.do("ask", "--incident=1", "--", "What is going on?", person="Chen")))
        self.assertEqual([item["subject"] for item in self.get("agent", person="Chen")["uses"]], ["What is going on?"])
        self.assertEqual(self.get("agent")["uses"], [])

    def test_exported_draft_is_marked(self):
        text = self.web.t("review.record_state_proposed")
        with mock.patch("aco.web.service.Web._command", lambda *_: [(0, f"Draft 1: report ({text})"), (1, "One <b> line"), (0, "Part:"), (1, "a")]):
            found = self.send("/api/export?arguments=drafts&arguments=1")[2]
        self.assertIn(text, found)
        self.assertIn("One &lt;b&gt; line", found)
        self.assertIn("<h2>Part</h2>", found)


class SampleAirport(Client, Case):
    """An admin can load the sample airport on the pages; nobody can load anything else there."""

    def setUp(self):
        super().setUp()
        self.catalogue = CATALOGUE
        with People(self.database, create=True) as people:
            for name, role in (("Li", "admin"), ("Zhao", "supervisor"), ("Qian", "engineer"), ("Chen", "duty-manager")):
                people.set_role(name, role, "Li")
        self.open()

    def test_only_an_admin_loads_only_the_sample(self):
        self.assertTrue(self.get("names")["empty"])  # the pages then offer the sample
        self.assertNotIn("empty", self.get("names", person="Nobody"))
        for person in ("Zhao", "Chen"):
            self.assertIn("refused", self.post("sample", person=person))
        self.assertIn("refused", self.do("load", str(CATALOGUE / "airport"), "--source", "airport"))
        self.assertNotIn("refused", self.post("sample"))
        self.assertGreater(len(self.get("names")["resources"]), 300)
        self.assertEqual(self.post("run", do="start", scenario="configuration-fault", speed=0).get("refused"), None)


@unittest.skipUnless(CHROME, "no browser")
class Browser(Client, WithModel):
    """Every page in a headless browser, in both languages: drawn, without refusals and without errors of its scripts."""
    PAGES = ("overview", "supervisor", "engineer", "simulation", "incident/1", "reviews", "settings", "help", "help/glossary",
             "help/data_sources", "help/ontology", "help/model_types", "help/model_relations", "help/model_rules", "wall")
    begin = Work.begin

    def setUp(self):
        super().setUp()
        self.close_all()
        Client.open(self, person="Zhao")

    def open(self, *arguments):
        WithModel.open(self, *arguments)

    def test_english(self):
        self.look("en", "overview", "simulation")  # before the first run the overview gives way to the simulation
        self.every_page("en")

    def test_cause_to_confirm(self):
        self.do("mode", "act")
        self.begin(self.unknown(), ask_cause=True)
        number = self.get("overview")["run"]["asks"][0]["number"]
        self.look("en", f"incident/{number}", contains=("needs its cause confirmed", "Continue without confirming", "Confirm this cause", "Send an engineer to check"))
        for page in ("supervisor", "incidents"):  # the address of an earlier version leads to the same page
            self.look("en", page, contains=("Confirm this cause", "Open incidents", "Maintenance windows"))
        self.do("check-cause", str(number), person="Zhao")
        self.look("en", "supervisor", contains=(f"The run paused for the cause of incident {number}.",))
        self.look("en", f"incident/{number}")
        for page in ("engineer", "maintenance"):
            self.look("en", page, contains=("Enter the result", "Result of the check", "Inspections"))

    def test_who_can_close(self):
        """The page of an incident says it to those who cannot."""
        Client.open(self, person="Qian")
        self.begin()
        self.look("en", "incident/1", contains=("Only a supervisor or an admin can take charge of this incident",))
        Client.open(self)  # an admin
        self.look("en", "incident/1", contains=("What was found and done",))

    def test_chinese(self):
        Client.open(self, "zh-CN", "Zhao")
        self.every_page("zh-CN")

    def every_page(self, language):
        self.begin()
        for view in ("technical", "business"):
            self.send("/api/own", {"view": view}, person="Zhao")
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda page: self.look(language, page), self.PAGES if view == "technical" else ("overview",)))

    def look(self, language, page, shown=None, contains=()):
        # On a slow machine, with four browsers at once, the time budget can end before a page is drawn: such a blank page
        # is asked for again. A page that stays blank, errors of its scripts and refusals still fail.
        for _ in range(3):
            dom, logged = self.dump(page)
            main = re.search(r'<main id="page"[^>]*>(.*?)</main>', dom, re.S)
            if main and main.group(1).strip():
                break
        where = f"{language} #/{page}"
        # only what the pages wrote, not messages of the browser about itself
        source = f"source: {self.web.server.address}/"
        self.assertEqual([line for line in logged.splitlines() if ":CONSOLE" in line and source in line], [], where)
        said = re.search(r'<div id="said"([^>]*)>(.*?)<button', dom, re.S)  # where the pages show what went wrong, errors too
        self.assertFalse(said and "refused" in said.group(1), f"{where}: {re.sub('<[^>]+>', ' ', said and said.group(2) or '')}")
        self.assertTrue(main and main.group(1).strip(), where)
        self.assertNotIn('class="notice"', main.group(1), where)
        self.assertIn(f'<html lang="{language}"', dom, where)
        for text in contains:
            self.assertIn(text, dom, where)
        if shown:
            self.assertIn(f'href="#/{shown}" aria-current="page"', dom, where)

    def dump(self, page):
        """The page as the browser has drawn it, and what the browser logged."""
        with tempfile.TemporaryDirectory() as profile:
            done = subprocess.run([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-proxy-server", f"--user-data-dir={profile}",
                                   "--enable-logging=stderr", "--v=0", "--virtual-time-budget=8000", "--dump-dom",
                                   f"{self.web.server.address}/#/{page}"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
            logged = done.stderr + next((path.read_text(encoding="utf-8", errors="replace") for path in [Path(profile) / "chrome_debug.log"]
                                         if path.exists()), "")  # where Windows writes it
        return done.stdout, logged


class DataSources(Client, WithModel):
    begin, wait = Work.begin, Client.wait

    def open(self, *arguments):
        WithModel.open(self, *arguments)

    def test_files_by_protocol_with_the_exchanges_of_the_run(self):
        self.collection.load("Li")
        Client.open(self)
        self.begin()  # a scenario that hands its data to ACO directly: nothing is read over the network
        overview, found = self.get("overview"), self.get("sources")
        speaks = overview["sources"].pop("speaks")
        self.assertEqual(overview["sources"], {"read": 0, "lost": None, "silent": [], "alarmed": []})
        self.assertEqual(speaks, found["speaks"])
        self.assertEqual(speaks["mec:controller:baggage-1"], [*(f"mec:conveyor:cv-t3-00{number}" for number in range(1, 5)), "mec:sorter:st-1"])
        self.assertEqual(speaks["it:switch:core-a"], ["it:switch:core-a"])
        self.assertEqual(len(found["sources"]), len(list((CATALOGUE / "points").glob("*.json"))))
        self.assertEqual(len({item["protocol"] for item in found["sources"]}), 11)
        self.assertTrue(all(item["exchange"] is None and item["points"] for item in found["sources"]))
        self.assertNotIn("simulated", json.dumps(found["sources"]))  # no logins
        reading = {"resource": "mec:power-supply:supply-1", "metric": "load_percent"}
        shown = {"file": "power.json", "at": 0, "question": {"hex": "00", "size": 1}, "answer": {"hex": "01", "size": 1}, "readings": [reading]}
        self.collection.store.keep_exchanges([{**shown, "run": overview["run"]["number"]}, {**shown, "file": "ups-a.json", "run": 99}])
        files = {item["file"]: item for item in self.get("sources")["sources"]}
        sources = {name: item["exchange"] for name, item in files.items()}
        self.assertEqual((sources["power.json"]["answer"]["hex"], sources["ups-a.json"]), ("01", None))  # only of this run
        self.assertEqual((files["power.json"]["silent"], files["ups-a.json"]["silent"]), (True, False))  # its last answer is long before the run's time
        self.assertEqual(sources["power.json"]["readings"], [{**reading, "alarm": False}])
        controller = "mec:controller:power"
        self.assertEqual(self.get("overview")["sources"], {"read": 1, "lost": "it:switch:core-b", "silent": [controller], "alarmed": [], "speaks": speaks})  # nothing at all answers
        self.collection.store.keep_exchanges([{**shown, "file": "fire-alarm.json", "at": 2**40, "run": overview["run"]["number"]}])
        self.assertEqual({name: self.get("overview")["sources"][name] for name in ("lost", "silent")}, {"lost": None, "silent": [controller]})
        own, whole, other = (self.get("resource", id=name)["sources"] for name in (reading["resource"], controller, "mec:circuit:chillers-1"))
        self.assertEqual([(item["controller"], len(item["readings"])) for item in (*own, *whole, *other)], [(controller, 1), (controller, 1)])
        self.assertEqual(self.get("resource", id="it:switch:core-a")["sources"], [])  # not read in this run
        self.assertEqual([item["file"] for item in self.get("sources", file="power.json")["sources"]], ["power.json"])


class Condition(Client, WithModel):
    begin, wait = Work.begin, Client.wait

    def open(self, *arguments):
        WithModel.open(self, *arguments)

    def test_card_and_side_panel(self):
        self.collection.load("Li")
        Client.open(self)
        self.begin("protocols-quiet")  # four conveyors and two escalators, nothing wears
        page = self.get("engineer")
        found, run = page["condition"], page["run"]["number"]
        self.assertEqual(len(found), 6)
        self.assertTrue(all(item["value"] >= 0.9 and item["why"] is None and item["incidents"] == [] for item in found))
        values = {item["resource"]: item["value"] for item in found}
        self.assertEqual(self.get("resource", id="mec:conveyor:cv-t3-009", run=run)["condition"], values["mec:conveyor:cv-t3-009"])
        self.assertIs(self.get("resource", id="it:switch:core-a", run=run)["condition"], False)  # wear not watched


class Wall(Client, WithModel):
    begin, wait = Work.begin, Client.wait

    def open(self, *arguments):
        WithModel.open(self, *arguments)

    def test_overview_with_the_last_changes(self):
        Client.open(self)
        self.begin()
        found = self.get("wall")
        self.assertEqual(found["run"]["number"], self.get("overview")["run"]["number"])
        changes = found["changes"]
        self.assertTrue(0 < len(changes) <= 10)
        self.assertEqual([item["at"] for item in changes], sorted((item["at"] for item in changes), reverse=True))
        self.assertIn("Incident opened", [item["text"] for item in changes if item["incident"] == 1])
        self.assertLessEqual(max(item["at"] for item in changes), found["run"]["now"])
        hit = [item for item in found["flights"] if item["effect"]]
        self.assertTrue(all(item["incident"] == 1 and item["needs"] for item in hit))
        self.assertEqual([item["incident"] for item in found["waiting"]], [1])  # a decision to make
        self.assertEqual((found["orders"], found["maintenance"]), ([], []))  # no work on site
        self.assertIsNone(found["last"])  # no incident closed yet
        unknown = {name for name, state in found["states"].items() if state == "unknown"}
        self.assertTrue(set(found["silent"]) < unknown)  # what the scenario does not simulate has not stopped
        slots = found["traffic"]  # passengers of the next three hours, by quarter hours
        self.assertEqual(len(slots), 12)
        self.assertEqual([moments.parse(item["at"]).minute % 15 for item in slots], [0] * 12)
        self.assertGreater(sum(item["departures"] + item["arrivals"] for item in slots), 0)
        self.assertTrue(all(item["kind"] in ("maintenance", "inspection", "wear") for item in found["coming"]))


class FailurePath(Client, WithModel):
    @slow
    def test_voltage_dip(self):
        self.collection.load("Li")
        self.simulation.run("voltage-dip")
        Client.open(self)
        incident = self.get("incident", number=1)
        boxes, edges = incident["diagram"]["boxes"], incident["diagram"]["edges"]
        drawn = {name for box in boxes for name in box["resources"]}
        self.assertLessEqual({item["service"] for item in incident["services"]}, drawn | set(incident["diagram"]["apart"]))
        place = {name: number for number, box in enumerate(boxes) for name in box["resources"]}
        self.assertEqual(boxes[0]["resources"], ["mec:power-supply:supply-1"])
        after = {}
        for here, there in edges:
            self.assertLess(boxes[here]["column"], boxes[there]["column"])
            after.setdefault(here, set()).add(there)
        reached, waiting = set(), [0]
        while waiting:
            for there in after.get(waiting.pop(), set()) - reached:
                reached.add(there)
                waiting.append(there)
        for name in ("apt:service:baggage-sorting", "mec:chiller:ch-1", "apt:service:comfort-halls", "mec:ups:it-a"):
            self.assertIn(place[name], reached, name)
        self.assertLessEqual(len(boxes), 24)
        self.assertGreater(incident["diagram"]["left_out"], 0)
        self.assertNotIn(CORE, place)

    def open(self, *arguments):
        WithModel.open(self, *arguments)
