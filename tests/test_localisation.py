import contextlib
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from unittest import mock

from aco.actions.service import RUNNING
from aco.incidents.learned import Learned
from aco.incidents.service import Incidents
from aco.people.service import People
from aco.pkg import i18n, settings
from aco.pkg.conditions import KINDS
from aco.pkg.i18n import PLACEHOLDER, Language, Translator, choose

from .support import (CONVEYOR, DATABASE, GATEWAY, ROOT, SERVICE, Airport, Case, enter, relation, resource,
                      sample, slow, write_json)

META = {"name": "Test", "plural": "one_other", "date": "{{year}}/{{month}}/{{day}}",
        "months": [str(number) for number in range(1, 13)], "decimal": ",", "group": "."}


def read(tag):
    return json.loads((i18n.LOCALES / f"{tag}.json").read_text(encoding="utf-8"))


def differences(one, other):
    """Keys and placeholders that only one of two translation files has. Plural endings may differ."""
    def collect(tree):
        tree = {key: value for key, value in tree.items() if key != "_meta"}
        return {(re.sub("_(one|other)$", "", key), name)
                for key, text in i18n.flatten(tree).items() for name in ["", *PLACEHOLDER.findall(text)]}
    return sorted(collect(one) ^ collect(other))


def marked(tree):
    """The texts with every letter replaced, so that other text in an output stands out."""
    if isinstance(tree, dict):
        return {key: value if key == "_meta" else marked(value) for key, value in tree.items()}
    return "".join(part if part.startswith("{{") else re.sub("[A-Za-z]", "§", part)
                   for part in re.split(r"({{\w+}})", tree))


def direct_texts(output, allowed=()):
    """English words in an output that are no identifiers, options, file names or allowed words."""
    output = re.sub(r"\S*[:\\]\S+|\S*/\S*/\S+|--?[a-z-]+", " ", output)  # Windows and POSIX paths, options
    return [word for word in re.findall(r"[A-Za-z_]+", output) if re.search("[a-z]{2}", word) and word not in allowed]


class TranslationFiles(Case):
    def language(self, texts, **meta):
        write_json(self.folder / "locales/xx.json", {"_meta": {**META, **meta}, **texts})
        shutil.copy(i18n.LOCALES / "en.json", self.folder / "locales/en.json")
        return Translator("xx", self.folder / "locales")

    def test_plural_rules(self):
        texts = {"alert_one": "{{count}} one", "alert_other": "{{count}} other"}
        for rule, forms in (("none", ["other", "other", "other"]), ("one_other", ["other", "one", "other"]),
                            ("zero_one_other", ["one", "one", "other"])):
            t = self.language(texts, plural=rule)
            self.assertEqual([t("alert", count=number) for number in (0, 1, 12)],
                             [f"{number} {form}" for number, form in zip((0, 1, 12), forms)], rule)

    def test_shipped_plurals(self):
        self.assertEqual([Translator("en")("find.count", count=n) for n in (0, 1, 12)],
                         ["0 resources", "1 resource", "12 resources"])
        chinese = {re.sub(r"\d+", "", Translator("zh-CN")("find.count", count=n)) for n in (0, 1, 12)}
        self.assertEqual(len(chinese), 1)

    def test_page_texts_without_plural_forms(self):
        """The page asks for a form of its own for 1. Chinese has none, so it gets the general Chinese text, not the English form."""
        texts = Translator("zh-CN").texts("web")
        self.assertNotIn("web.head_abnormal_one", texts)
        self.assertEqual(texts["web.head_abnormal"], "{{count}} 项资源异常")
        self.assertEqual(Translator("en").texts("web")["web.head_abnormal_one"], "1 resource is abnormal")

    def test_missing_value(self):
        with self.assertRaisesRegex(ValueError, "tag"):
            Translator("en")("lang.current", name="English")

    def test_unknown_plural_rule(self):
        with self.assertRaisesRegex(ValueError, "unknown plural rule"):
            self.language({}, plural="slavic")

    def test_incomplete_meta(self):
        write_json(self.folder / "xx.json", {"_meta": {"name": "Test"}})
        with self.assertRaisesRegex(ValueError, "plural"):
            Language(self.folder / "xx.json")

    def test_missing_text_shows_english_and_is_recorded(self):
        t = self.language({"yes": "sim"})
        with self.assertLogs("aco.i18n") as log:
            self.assertEqual((t("yes"), t("no"), t("no")), ("sim", "no", "no"))
        self.assertEqual(t.missing, {"no"})
        self.assertEqual(len(log.output), 1)

    def test_files_have_the_same_keys_and_placeholders(self):
        self.assertEqual(differences(read("en"), read("zh-CN")), [])

    def test_differences_are_found(self):
        changed = read("zh-CN")
        del changed["yes"]
        changed["lang"]["current"] = "{{name}}"
        self.assertEqual(differences(read("en"), changed), [("lang.current", "tag"), ("yes", "")])

    def test_dates_and_numbers(self):
        english, chinese = Translator("en"), Translator("zh-CN")
        day = datetime.date(2026, 12, 12)
        self.assertEqual((english.format(day), chinese.format(day)), ("12 Dec 2026", "2026年12月12日"))
        self.assertEqual((english.format(1234.5), chinese.format(1234.5)), ("1,234.5", "1,234.5"))
        self.assertEqual(self.language({}).format(1234.5), "1.234,5")
        moment = datetime.datetime(2026, 12, 12, 8, 5, tzinfo=datetime.UTC)
        self.assertEqual(english.format(moment), "12 Dec 2026 08:05:00 UTC")

    def test_content(self):
        t = Translator("en")
        self.assertEqual(t.content("CV-T3-012"), "CV-T3-012")
        self.assertEqual(t.content({"zh-CN": "输送机", "en": "Conveyor"}), "Conveyor")
        self.assertEqual(t.content({"zh-CN": "输送机"}), "输送机 [not translated]")


class ChoiceOfLanguage(Case):
    def test_order(self):
        chinese, english = {"LANG": "zh_CN.UTF-8"}, {"LANG": "en_US.UTF-8"}
        self.assertEqual(choose("zh", "en", english, "en_US"), "zh-CN")
        self.assertEqual(choose(None, "zh-CN", english, "en_US"), "zh-CN")
        self.assertEqual(choose(None, None, chinese, "en_US"), "zh-CN")
        self.assertEqual(choose(None, None, {"LC_ALL": "en_US", **chinese}, "zh_CN"), "en")
        self.assertEqual(choose(None, None, {}, "zh_CN"), "zh-CN")
        self.assertEqual(choose(None, None, {}, None), "en")

    def test_forms_of_chinese_and_other_languages(self):
        for wish in ("zh", "zh-Hans", "zh-TW", "zh_HK.UTF-8"):
            self.assertEqual(choose(wish), "zh-CN")
        self.assertEqual(choose(None, None, {"LANG": "fr_FR.UTF-8"}, "fr_FR"), "en")

    def test_language_that_is_not_offered(self):
        code, _, error = self.run_aco("lang", "--lang", "fr", own=False)
        self.assertEqual(code, 2)
        self.assertIn("The language fr is not available. Available: en, zh-CN.", error)

    def test_choice_is_remembered(self):
        self.assertIn("Language: English (en)", self.run_aco("lang", own=False)[1])
        self.assertEqual(self.run_aco("lang", "zh", own=False)[0], 0)
        self.assertEqual(settings.read()["language"], "zh-CN")
        self.load(*sample())
        self.assertIn("类型：数据库", self.run_aco("show", DATABASE)[1])
        self.assertIn("Type: 数据库", self.run_aco("show", DATABASE, "--lang", "en")[1])

    def test_unreadable_settings_are_ignored(self):
        write_json(settings.folder() / "settings.json", ["zh-CN"])
        self.assertEqual(settings.read(), {})

    def test_start_with_an_encoding_without_chinese(self):
        done = subprocess.run([sys.executable, "-m", "aco", "lang", "zh", "--db", str(self.database)], cwd=ROOT,
                              capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp1252"})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("zh-CN", done.stdout.decode("utf-8"))
        self.assertRegex(done.stdout.decode("utf-8"), "[一-鿿]")

    def test_further_language_needs_only_a_file(self):
        locales = self.folder / "locales"
        shutil.copytree(i18n.LOCALES, locales)
        texts = read("en")
        texts["_meta"]["name"] = "Deutsch"
        texts["lang"]["current"] = "Sprache: {{name}} ({{tag}})"
        write_json(locales / "de.json", texts)
        output = self.run_aco("lang", "--lang", "de", own=False, locales=locales)[1]
        self.assertIn("Sprache: Deutsch (de)", output)
        self.assertIn("de, en, zh-CN", output)


class SameInBothLanguages(Case):
    def test_same_result(self):
        self.load(*sample())
        for command in (("impact", DATABASE), ("causes", GATEWAY), ("find",)):
            found = [re.findall(r"(?:it|mec|apt):[a-z0-9:-]+|\d+", self.run_aco(*command, "--lang", tag)[1])
                     for tag in ("en", "zh-CN")]
            self.assertEqual(*found)
            self.assertTrue(found[0])

    def test_refusal_in_chinese(self):
        enter(self.database)
        folder = self.files([resource(CONVEYOR, team=None)])
        code, _, error = self.run_aco("load", str(folder), "--source", "a", "--by", "Li", "--lang", "zh-CN")
        self.assertEqual(code, 1)
        self.assertRegex(error, f"{CONVEYOR}：.*team")


GRAPH_COMMANDS = ("load", "find", "show", "impact", "causes", "history", "pending", "confirm", "conflicts", "decide",
                  "stale")
RUN_COMMANDS = ("scenarios", "run", "runs", "incidents", "incident", "confirm-cause", "check-cause", "close", "receive", "evidence",
                "quarantine", "expire", "continue", "mode", "actions", "action", "approve", "reject", "clear",
                "work-orders", "work-order", "finish", "people", "person", "password", "refusals", "messages", "take", "services",
                "noise", "maintenance", "choices", "request", "report", "reviews", "review", "accept", "decline",
                "follow-ups", "follow-up", "load-points", "points", "collect", "equipment", "condition",
                "load-failures", "failures", "flights", "quiet", "alarms", "alarm-over", "inspections", "inspected",
                "cooling", "supplies", "learn", "learned", "assistant", "load-documents", "ask", "explain",
                "suggest", "lessons", "draft-report", "answers", "judge", "drafts", "accept-draft", "decline-draft", "runbooks", "measure", "figures", "compare",
                "serve", "reset")


class Artificial:
    """Runs commands in an artificial language; English words then come from the code itself."""
    # LI, an admin, runs all commands but these, which need WANG, a supervisor.
    OPERATIONS = ("take", "confirm-cause", "close", "request", "approve", "reject", "clear", "finish", "report", "accept", "decline",
                  "follow-up", "maintenance", "messages")

    def prepare(self):
        self.locales = self.folder / "locales"
        texts = {**marked(read("en")), "_meta": META}
        write_json(self.locales / "en.json", texts)
        write_json(self.locales / "xx.json", texts)
        with People(self.database, create=True) as people:
            for name, role in (("LI", "admin"), ("WANG", "supervisor"), ("SUN", "supervisor"), ("CHEN", "duty-manager")):
                people.set_role(name, role, "LI")
        settings.save(person="LI")

    def going_on(self, call):
        """call, while the runs seem to go on: then active alerts are not ended by closing."""
        with contextlib.closing(sqlite3.connect(self.database, isolation_level=None)) as db:
            ended = db.execute("SELECT number, ended FROM signals_run").fetchall()
            db.execute("UPDATE signals_run SET ended = NULL")
            try:
                return call()
            finally:
                db.executemany("UPDATE signals_run SET ended = ? WHERE number = ?", [(at, number) for number, at in ended])

    def output(self, *arguments, expected=0):
        if arguments[0] in self.OPERATIONS and "--help" not in arguments and arguments[-2:] not in (("--by", "SUN"), ("--by", "CHEN")):
            arguments = *(item for place, item in enumerate(arguments) if "--by" not in arguments[max(place - 1, 0):place + 1]), "--by", "WANG"
        code, out, error = self.run_aco(*arguments, "--lang", "xx", locales=self.locales)
        self.assertEqual(code, expected, (arguments, error))
        return out + error

    def check(self, outputs, *more):
        allowed = {*GRAPH_COMMANDS, *RUN_COMMANDS, "cause", "work", "orders", "order", "follow",
                   "ups", "up", "lang", "aco", "me", "xx", "en", "Test", "admin", "engineer", "supervisor",
                   "viewer", "duty-manager", "duty", "manager", "airport", "business", "technical", "alarm", "over", "draft", "documents", *more}
        for output in outputs:
            self.assertIn("§", output)
            self.assertEqual(direct_texts(output, allowed), [], output)


class TextsInCode(Artificial, Case):
    def setUp(self):
        super().setUp()
        self.prepare()

    def test_every_command(self):
        resources, relations = sample()
        relations.append(relation(CONVEYOR, "DEPENDS_ON", SERVICE, origin="discovery", confidence=0.5))
        resources[6]["fields"] = {"length_m": 10, "model": "X", "reversible": True, "protocol": "A"}
        by = ("--by", "LI")
        first = str(self.files(resources, relations, "FIRST"))
        second = str(self.files([resource(CONVEYOR, status="standby", tags=["T"])], name="SECOND"))
        outputs = [
            self.output("load", first, "--source", "A", "--check", *by),
            self.output("load", first, "--source", "A", *by),
            self.output("load", second, "--source", "B", *by),
            self.output("find"),
            self.output("show", CONVEYOR),
            self.output("impact", DATABASE),
            self.output("impact", "apt:service:displays"),
            self.output("impact", SERVICE),
            self.output("causes", GATEWAY),
            self.output("causes", "apt:room:hall"),
            self.output("pending"),
            self.output("confirm", CONVEYOR, "DEPENDS_ON", SERVICE, *by),
            self.output("confirm", CONVEYOR, *by),
            self.output("show", CONVEYOR),
            self.output("pending"),
            self.output("conflicts"),
            self.output("decide", "1", "--use", "other", *by),
            self.output("decide", "2", "--use", "current", *by),
            self.output("conflicts"),
            self.output("history", CONVEYOR),
            self.output("stale"),
            self.output("impact", "it:database:none", expected=1),
            self.output("decide", "9", "--use", "other", *by, expected=1),
            self.output("decide", "1", "--use", "maybe", expected=2),
            self.output("decide", "x", "--use", "other", *by, expected=2),
            self.output("load", expected=2),
            self.output("find", "--type", expected=2),
            self.output("unknown", expected=2),
            self.output("find", "extra", expected=2)]
        outputs += [self.output("reset", *by).replace("before-reset", ""), self.output("reset", "--by", "CHEN", expected=1)]
        outputs += [self.output(command, "--help") for command in GRAPH_COMMANDS + RUN_COMMANDS]
        for arguments in (("--help",), ("lang", "--help"), ("lang",), ("me", "--help"), ("me",), ("me", "WANG")):
            outputs.append(self.run_aco(*arguments, "--lang", "xx", own=False, locales=self.locales)[1])
        self.check(outputs, "check", "current", "other", "maybe", "extra", "unknown", "act", "advice", "usual", "fixed", "detect", "recover", "alerts", "actions",
                   "undone", "repeats", "wear", "agreement")

    def test_direct_text_is_found(self):
        self.assertEqual(direct_texts("§§§ 3\nLoaded it:host:h1 --all"), ["Loaded"])


def chinese_only(content):
    """The catalogue without English texts, so that they cannot hide a text from the code."""
    if isinstance(content, list):
        return [chinese_only(item) for item in content]
    if not isinstance(content, dict):
        return content
    if "en" in content:
        return content["zh-CN"]
    return {key: "文字" if key in ("name", "text") and isinstance(value, str) else chinese_only(value)
            for key, value in content.items()}


class TextsOfRuns(Artificial, Airport):
    def setUp(self):
        super().setUp()
        for path in self.catalogue.rglob("*.json"):
            write_json(path, chinese_only(json.loads(path.read_text(encoding="utf-8"))))
        self.database.unlink()
        self.prepare()
        self.run_aco("load", str(self.catalogue / "airport"), "--source", "airport", "--by", "LI")

    @slow
    def test_every_command(self):
        database, gateway, by = "it:database:fids-01", "it:gateway:flight-info", ("--by", "LI")
        self.scenario(unreadable=[{"source": name, "at_minute": 5} for name in ("logs", "traces", "changes")],
                      faults=[self.fault(gateway, metrics={"response_time": {"factor": 8}})],
                      alerts=[{"resource": gateway, "at_minute": 12, "text": "告警"}],
                      silent=[{"resource": "it:host:a-01", "at_minute": 15}])
        late = self.folder / "late.jsonl"
        good = {"kind": "metric", "source": "readings", "resource": database, "metric": "query_time", "value": 1,
                "unit": "ms", "quality": "good", "at": "2026-12-12T08:00:01+08:00"}
        late.write_text("\n".join(json.dumps({**good, **change}) for change in (
            {}, {"unit": "s"}, {"resource": ""}, {"resource": "it:host:none"}, {"metric": "x"}, {"quality": "x"},
            {"at": "2026-12-12T08:00:01"}, {"at": "2027-01-01T00:00:00Z"})), encoding="utf-8")
        outputs = [
            self.output("runs"), self.output("scenarios") + "§",
            self.output("run", "configuration-fault"), self.output("run", "load-peak"), self.output("run", "changed"),
            self.output("figures"), self.output("run", "load-peak", "--limits", "fixed"),
            self.output("run", "load-peak", "--without-actions"), self.output("compare", "2", "4"), self.output("compare", "2", "5"),
            self.output("compare", "1", "2", expected=1), self.output("compare", "2", "2", expected=1),
            *(self.output("figures", "1-2", "3-5", "--show", name) for name in ("detect", "recover", "alerts", "cause", "repeats", "wear")),
            self.output("figures", "x", expected=1),
            self.output("runs"), self.output("incidents"), self.output("incidents", "--run", "1"),
            *(self.output("incident", str(number)) for number in (1, 2, 3)),
            self.output("confirm-cause", "1", database, *by), self.output("close", "1", *by),
            self.output("run", "configuration-fault"), self.output("incident", "1"), self.output("incident", "4"),
            self.output("evidence", database, "--run", "1"), self.output("evidence", gateway, "--run", "3"),
            self.output("evidence", "it:rack:a01"), self.output("quarantine"), self.output("receive", str(late)),
            self.output("quarantine"), self.output("expire"),
            self.output("close", "1", *by, expected=1), self.going_on(lambda: self.output("close", "3", *by, expected=1)),
            self.output("close", "3", *by), self.output("incident", "3"),
            self.output("close", "99", *by, expected=1), self.output("incidents", "--run", "99", expected=1),
            self.output("run", "none", expected=1), self.output("evidence", database, "--since", "X", expected=1)]
        outputs += self.outputs_of_actions(by)
        outputs += self.outputs_for_people(by)
        outputs += self.outputs_of_scenarios(by)
        sources = ("logs", "traces", "changes", "alerts", "readings")
        scenarios = {"none", "Redfish"} | {word for path in (self.catalogue / "scenarios").glob("*.json") for word in path.stem.split("-")}
        simulated = ("running", "idle_timeout", "done", "LI", "WANG", "SUN", "CHEN", "act", "advice", "line")  # log and change texts are data and are not translated
        self.check(outputs, *sources, *scenarios, *simulated, "ms", "min", "ppm", "Mbit", "query_time", "quality")

    def outputs_of_actions(self, by):
        """Runs 5 and later, with every outcome of an action that the commands can show."""
        wrong = [{"do": "restore_setting", "result": "no_effect"}, {"do": "apply_setting", "result": "not_completed"}]
        outputs = [self.output("mode"), self.output("mode", "act", *by), self.output("actions", "--run", "3"),
                   self.output("run", "configuration-fault")]
        waiting = json.loads(self.output("actions", "--json"))[-1]["number"]
        number, missing = str(waiting), "999"
        outputs += [
            self.output("continue", "--minutes", "1"), self.output("action", number), self.output("actions"),
            self.output("approve", number, *by), self.output("continue"), self.output("action", number),
            self.output("approve", number, *by, expected=1), self.output("approve", missing, *by, expected=1),
            self.output("continue", expected=1), self.output("reviews"), self.output("follow-ups")]
        reviewed = str(json.loads(self.output("reviews", "--json"))[-1]["incident"])
        outputs += [
            self.output("review", reviewed), self.output("accept", "1", *by, "--owner", "LI", "--due", "2020-01-01"),
            self.output("accept", "2", *by), self.output("decline", "3", *by, "--reason", "重复"),
            self.output("follow-ups"), self.output("follow-up", "1", *by, "--done"), self.output("follow-ups"),
            self.output("follow-up", "1", *by, expected=1), self.output("review", reviewed),
            self.output("review", reviewed, "--export", str(self.folder / "review.md")),
            self.output("review", missing, expected=1)]
        self.change_file("scenarios/changed", lambda content: content.clear() or content.update(
            json.loads((self.catalogue / "scenarios/configuration-fault.json").read_text(encoding="utf-8")),
            operations=wrong))
        outputs.append(self.output("run", "changed"))
        number = str(json.loads(self.output("actions", "--json"))[-1]["number"])
        outputs += [self.output("approve", number, *by), self.output("continue"), self.output("action", number),
                    self.output("work-orders"), self.output("run", "configuration-fault"), self.output("actions"),
                    self.output("clear", "it:database:fids-01", "--note", "X", *by),
                    self.output("run", "configuration-fault")]
        number = str(json.loads(self.output("actions", "--json"))[-1]["number"])
        outputs += [self.output("reject", number, "--reason", "重复", *by), self.output("action", number),
                    self.output("continue")]
        order = str(json.loads(self.output("work-orders", "--json"))[-1]["number"])
        outputs += [self.output("work-order", order), self.output("finish", order, *by, expected=1),
                    self.output("finish", order, "--note", "重复", *by), self.output("work-order", order),
                    self.output("incidents"), self.output("runs"), self.output("mode", "advice", *by)]
        return outputs


    def outputs_for_people(self, by):
        """Roles, messages, urgency and everything that the commands show about risk."""
        east, host, viewer = "apt:service:flight-displays-east", "it:host:a-01", ("--by", "CHEN")
        outputs = [
            self.output("people"), self.output("person", "NEW", "--role", "engineer", *by),
            self.output("person", "NEW", "--remove", *by), self.output("person", "NEW", "--remove", *by, expected=1),
            self.output("person", "LI", "--role", "duty-manager", *viewer, expected=1), self.output("refusals") + "§",
            self.output("find", "--by", "NOBODY", expected=1), self.output("refusals") + "§",
            self.output("messages"), self.output("messages"), self.output("messages", "--all"),
            self.output("services"), self.output("services", "--run", "1"), self.output("noise"),
            self.output("choices"), self.output("choices", "--priority", "P0,P1", "--service", east, "--system", "IT",
                                                "--view", "business"),
            self.output("choices", "--priority", "P9", expected=1), self.output("choices", "--system", "X", expected=1),
            self.output("incident", "1"), self.output("incident", "2"), self.output("choices", "--reset"),
            self.output("choices", "--view", "technical"), self.output("maintenance"),
            self.output("maintenance", host, "--until", "2026-12-12T10:00", "--note", "X", "--from", "2026-12-12T07:00", *by),
            self.output("maintenance", "it:database:fids-01", "--until", "2026-12-12T10:00", "--note", "X",
                        "--from", "2026-12-12T07:00", *by),
            self.output("maintenance"), self.output("maintenance", "--end", "1", *by),
            self.output("maintenance", "--end", "1", *by, expected=1), self.output("maintenance"),
            self.output("mode", "act", *by)]
        self.output("run", "configuration-fault")  # with maintenance on the database
        number = str(json.loads(self.output("incidents", "--json"))[0]["number"])
        outputs += [self.output("incident", number, "--view", view) for view in ("business", "technical")]
        outputs += [self.output("maintenance", "--end", "2", *by),
                    self.output("report", east, "--text", "文字", *by),
                    self.output("report", "apt:service:passenger-wifi", "--text", "文字", *by), self.output("work-orders")]
        # High risk: the displays still work at the peak. Then too few supervisors, and a risk that rises.
        self.change_file("targets", lambda content: content.update(services={}))
        self.scenario(flight_load=[{"from_minute": 0, "load": "peak"}, {"from_minute": 40, "load": "low"}])
        outputs.append(self.output("run", "changed"))
        number = str(json.loads(self.output("actions", "--json"))[-1]["number"])
        outputs += [self.output("action", number), self.output("approve", number, *by),
                    self.output("approve", number, *by, expected=1), self.output("action", number), self.output("actions"),
                    self.output("person", "SUN", "--role", "engineer", *by), self.output("action", number),
                    self.output("person", "SUN", "--role", "supervisor", *by),
                    self.output("approve", number, "--by", "SUN")]
        db = sqlite3.connect(self.database)
        db.execute("UPDATE signals_flight_load SET load = 'low'")
        db.commit()
        db.close()
        outputs.append(self.output("action", number))
        incident = str(json.loads(self.output("incidents", "--json"))[0]["number"])
        outputs += [self.output("take", incident, *by, expected=1), self.output("request", incident, "NONE", *by, expected=1),
                    self.output("take", incident, *viewer, expected=1), self.output("continue"),
                    self.output("incident", incident), self.output("noise"), self.output("services")]
        return outputs


    def outputs_of_scenarios(self, by):
        """Long lists, a standby and the work orders for its repair."""
        outputs = []
        self.output("mode", "act", *by)
        for scenario, cause in (("stalled-feed", "it:message-service:airport"), ("pier-network", "it:switch:dist-east")):
            outputs.append(self.output("run", scenario))
            incident = str(json.loads(self.output("incidents", "--json"))[0]["number"])
            number = str(json.loads(self.output("actions", "--json"))[-1]["number"])
            outputs += [self.output("incident", incident), self.output("confirm-cause", incident, cause, *by),
                        self.output("approve", number, *by)]
            self.run_aco("approve", number, "--by", "SUN")
            outputs += [self.output("continue"), self.output("action", number), self.output("incident", incident),
                        self.output("review", incident), self.output("services"), self.output("work-orders")]
        outputs += [self.output("run", "pier-network-no-standby"), self.output("work-orders"),
                    self.output("run", "quiet-night"), self.output("incidents"),
                    self.output("messages", "--by", "WANG"),
                    self.output("cooling"), self.output("cooling", "--results")]
        self.output("load-points", *by)
        self.change_file("scenarios/cooling-day", lambda content: content.update(minutes=125))
        outputs += [self.output("run", "cooling-day"), self.output("cooling")]
        number = str(json.loads(self.output("actions", "--json"))[-1]["number"])
        outputs += [self.output("action", number), self.output("approve", number, *by), self.output("continue"),
                    self.output("action", number), self.output("actions"), self.output("cooling"),
                    self.output("cooling", "--results"), self.output("runs"), self.output("supplies"),
                    self.output("run", "flight-peak-change"), self.output("supplies"), self.output("incidents")]
        incident = json.loads(self.output("incidents", "--json"))[0]["number"]
        outputs += [self.output("incident", str(number), "--view", view) for number in (incident, incident + 1)
                    for view in ("business", "technical")]
        outputs.append(self.output("messages", *by))
        return outputs


class TextsOfEquipment(Artificial, Airport):
    """Conveyors that wear, with every outcome that the commands can show."""

    def setUp(self):
        super().setUp()
        for path in self.catalogue.rglob("*.json"):
            write_json(path, chinese_only(json.loads(path.read_text(encoding="utf-8"))))
        for name in ("conveyor", "sorter", "controller"):
            self.change_file(f"metrics/{name}", lambda content: [item.update(interval_s=300) for item in content.values()])
        for side in (1, 2):
            self.change_file(f"points/baggage-{side}", lambda content: [item.update(interval_s=300)
                                                                        for item in content["points"]])
        senders = ["mec:controller:baggage-1", "mec:controller:baggage-2", self.BELT, self.STANDBY]
        for name in ("wear", "connection"):
            self.change_file(f"scenarios/conveyor-{name}", lambda content: content.update(step_s=300, senders=senders))
        self.database.unlink()
        self.prepare()
        self.run_aco("load", str(self.catalogue / "airport"), "--source", "airport", "--by", "LI")

    BELT, STANDBY = "mec:conveyor:cv-t3-003", "mec:conveyor:cv-t3-005"

    @slow
    def test_every_command(self):
        by, belt, standby = ("--by", "LI"), self.BELT, self.STANDBY
        outputs = [
            self.output("points"), self.output("run", "conveyor-wear", expected=1), self.output("collect", expected=1),
            self.output("load-points", *by), self.output("points"), self.output("failures"),
            self.output("load-failures", *by), self.output("load-failures", *by), self.output("failures"),
            self.output("failures", "drive-bearing-worn"), self.output("failures", "x", expected=1),
            self.output("run", "conveyor-wear"),
            self.output("incident", "1"), self.output("condition"), self.output("condition", belt),
            self.output("condition", standby), self.output("condition", "it:database:fids-01", expected=1),
            self.output("work-orders"), self.output("work-order", "1"),
            self.output("finish", "1", "--note", "重复", expected=1),
            self.output("finish", "1", "--note", "重复", "--found", "x", expected=1),
            self.output("finish", "1", "--note", "重复", "--replaced", " ", expected=1),
            self.output("finish", "1", "--note", "重复", "--replaced", "轴承", "--found", "drive-bearing-worn"),
            self.output("work-order", "1"), self.output("incident", "1"), self.output("failures", "drive-bearing-worn"),
            self.output("condition", belt), self.output("run", "conveyor-connection"),
            self.output("finish", "2", "--note", "重复", "--found", "other"), self.output("incident", "2"), self.output("evidence", belt),
            self.output("condition", belt), self.output("equipment", "--minutes", "0"),
            self.output("collect", "--minutes", "0"), self.output("condition"),
            self.output("learned"), self.output("learned", "--stop", *by, expected=1),
            self.output("learn", "--runs", "0", *by, expected=1), self.output("learn", "--runs", "1", *by),
            self.output("learned"), self.output("learned", "--use", "9", *by, expected=1)]
        outputs += self.outputs_of_advice()
        self.change_file("points/baggage-1", lambda content: content["points"][0].pop("unit"))
        self.change_file("points/baggage-2", lambda content: content.update(address="10.0.0.1:502"))
        outputs.append(self.output("load-points", expected=1))
        self.change_file("points/baggage-1", lambda content: content["points"][0].update(unit="X", address="input:1"))
        outputs.append(self.output("load-points", expected=1))
        self.run_aco("run", "configuration-fault")
        outputs.append(self.output("condition"))
        self.check(outputs, "conveyor", "wear", "connection", "bags", "min", "mm", "unit", "ms", "Modbus", "TCP",
                   "equipment", "changes", "input", "load", "baggage", "json", "drive", "bearing", "worn", "chiller", "fouled",
                   "belt", "loose", "object", "jammed", "other", "none", "found", "AssetOpsBench", "Apache", "BACnet", "PostgreSQL", "Prometheus", "Redfish", "Sample", "Conveyor", "WANG")


    def outputs_of_advice(self):
        """Every advice and every opinion, without a run for each."""
        found, cost = [], {"now": 7.0, "later": 2.4, "failure": 60}
        for do, reason, more in (("watch", "far", {"cost": {**cost, "later": None}}), ("inspect", "learned", {"by": self.LATER}),
                                 ("inspect", "too_little", {}), ("repair", "reached", {}),
                                 ("repair", "quiet", {"at": self.LATER, "until": self.LATER, "free": True, "cost": cost}),
                                 ("repair", "quiet", {"at": self.LATER, "until": self.LATER, "free": False, "cost": cost}),
                                 ("repair", "no_quiet", {"cost": {**cost, "later": None}})):
            with mock.patch.object(Incidents, "advice", lambda *_, item={"cost": None, "do": do, "reason": reason, **more}: item):
                found.append(self.output("condition", self.BELT))
        for state, reason in (("warns", None), ("watches", None), *(("no_advice", name) for name in
                                                                   ("model", "missing", "learning", "unknown"))):
            item = {"version": 1, "runs": 8, "state": state, "reason": reason, "metrics": []}
            with mock.patch.object(Learned, "opinion", lambda *_, item=item: item):
                found.append(self.output("condition", self.BELT))
        self.assertEqual(len(set(found)), 13)
        return found

    LATER = "2026-12-13T10:00:00Z"


class KeysInCode(Case):
    """Keys that are put together in the code, so that no text is missing for a rare outcome."""

    def test_every_outcome_has_texts(self):
        texts = i18n.flatten(read("en"))
        code = "".join((ROOT / "aco/actions" / name).read_text(encoding="utf-8")
                       for name in ("service.py", "rules.py", "lines.py", "cooling.py"))
        steps = {kind for kind in re.findall(r'record\((?:proposal|item)(?: \| [^"]*?)?, "(\w+)"', code)} | {"proposed", "refused"}
        self.assertGreater(len(steps), 15)
        for kind in steps:
            self.assertIn(f"action.did_{kind}", texts)
            if kind != "refused":
                self.assertIn(f"action.state_{kind}", texts)
        for key in re.findall(r'"((?:refused|work_order)\.\w+[a-z])"', code):
            self.assertIn(key, texts)
        for name, keys in (("condition", ("standing", "missing", "learning", "no_limit", "why_unknown", "why_no_decline",
                                          "why_reached", "why_too_little")),
                           ("cause", KINDS), ("alert", ("declining",)),
                           ("cooling", ("why_no_readings", "why_old_data", "why_incident", "why_no_saving", "why_no_help",
                                        "did_rehearsed", "did_verified", "did_check_failed", "did_expired",
                                        "state_verified", "state_undone", "state_expired", "more_itself",
                                        "more_weather", "more_people", "more_rest"))):
            for key in keys:
                self.assertIn(f"{name}.{key}", texts)
        for kind in steps - {*RUNNING, "refused", "rehearsed", "approved_once", "risk_risen"}:
            self.assertIn(f"refused.action_{kind}", texts)
