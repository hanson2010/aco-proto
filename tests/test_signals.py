import json

from aco.pkg import times

from .support import Airport, write_json

NOW = 1_800_000_000
DATABASE, GATEWAY = "it:database:fids-01", "it:gateway:flight-info"


def metric(at=NOW, **changes):
    return {"kind": "metric", "source": "readings", "resource": DATABASE, "metric": "query_time",
            "at": times.text(at), "value": 12.5, "unit": "ms", "quality": "good", **changes}


def event(kind, identifier, at=NOW, **changes):
    content = {"log": {"level": "error", "text": "full"}, "trace": {"trace": "r1", "parent": None, "duration_ms": 5},
               "change": {"text": "new setting"}, "alert": {"text": "disk"}}[kind]
    return {"kind": kind, "id": identifier, "source": f"{kind}s", "resource": DATABASE, "at": times.text(at),
            **content, **changes}


def source(name, covers, state="readable", at=NOW, resources=None):
    return {"kind": "source", "source": name, "covers": covers, "resources": resources, "state": state,
            "at": times.text(at)}


class Signal(Airport):
    def setUp(self):
        super().setUp()
        self.open()
        self.run_number = self.signals.start_run(NOW)

    def take(self, *events):
        return self.signals.take(self.run_number, events)

    def readings(self, name="query_time"):
        return self.signals.readings(self.run_number, DATABASE, name, 0, NOW * 2)

    def events(self, kind, resource=DATABASE, since=NOW - 100, until=NOW + 100):
        return self.signals.events(self.run_number, kind, resource, since, until)


class Intake(Signal):
    def refused(self, item, reason, **values):
        before = len(self.signals.quarantine(self.run_number))
        self.assertEqual(self.take(item)["quarantined"], 1)
        found = self.signals.quarantine(self.run_number)
        self.assertEqual(len(found), before + 1)
        self.assertEqual((found[-1]["reason"], found[-1]["values"], found[-1]["content"]), (reason, values, item))
        return found[-1]

    def test_each_reason_for_quarantine(self):
        self.refused(metric(resource="it:database:none"), "unknown_resource", resource="it:database:none")
        self.refused(metric(resource=["x"]), "unknown_resource", resource="['x']")
        no_resource = event("alert", "a1")
        del no_resource["resource"]
        self.assertEqual(self.refused(no_resource, "missing_resource")["source"], "alerts")
        self.refused(metric(metric="speed"), "unknown_metric", resource=DATABASE, metric="speed")
        self.refused(metric(unit="s"), "wrong_unit", metric="query_time", unit="s", expected="ms")
        self.refused(metric(at=NOW) | {"at": "2027-01-15T10:00:00"}, "no_time_zone", at="2027-01-15T10:00:00")
        self.refused(metric(at=NOW + 600), "clock_ahead", source="readings", seconds=600)
        for item, field in ((metric(quality="fine"), "quality"), (metric(value="12"), "value"), (metric() | {"at": 5}, "at"),
                            (metric(source=None), "source"), (event("log", ""), "id"), ({"kind": "mail"}, "kind"),
                            (event("log", "l1", level="loud"), "level"), (event("change", "c1", text=""), "text"),
                            (event("trace", "t1", duration_ms=-1), "duration_ms"), (source("x", ["smell"]), "covers")):
            self.refused(item, "bad_field", field=field)
        self.refused("text", "bad_field", field="kind")
        self.assertEqual(self.readings(), [])

    def test_small_clock_difference_is_accepted(self):
        self.assertEqual(self.take(metric(at=NOW + 60))["accepted"], 1)

    def test_bad_quality_is_stored(self):
        self.take(metric(quality="bad"))
        self.assertEqual([(item.value, item.quality) for item in self.readings()], [(12.5, 2)])

    def test_local_time_is_stored_in_utc(self):
        self.take(event("change", "c1") | {"at": "2027-01-15T10:00:00+08:00"})
        found = self.signals.evidence(self.run_number, DATABASE, 0, NOW)["change"]["items"]
        self.assertEqual(found[0]["at"], "2027-01-15T02:00:00Z")

    def test_repeated_delivery(self):
        change = event("change", "c1")
        self.assertEqual([self.take(change, metric())["accepted"], self.take(change, metric())["repeated"]], [2, 2])
        self.assertEqual((len(self.events("change").items), len(self.readings())), (1, 1))
        other = self.signals.start_run(NOW)
        self.assertEqual(self.signals.take(other, [change])["accepted"], 1)

    def test_all_kinds_for_one_resource(self):
        self.take(metric(), *(event(kind, f"{kind}-1") for kind in ("log", "trace", "change", "alert")))
        found = self.signals.evidence(self.run_number, DATABASE, NOW - 10, NOW + 10)
        self.assertEqual([item["metric"] for item in found["metrics"]], ["query_time"])
        self.assertEqual([len(found[kind]["items"]) for kind in ("log", "trace", "change", "alert")], [1, 1, 1, 1])


class Queries(Signal):
    def test_failed_empty_and_found(self):
        self.assertEqual(self.events("log").state, "failed")  # no source covers logs
        self.take(*(source(f"{kind}s", [kind]) for kind in ("log", "trace", "change")))
        for kind in ("log", "trace", "change"):
            answer = self.events(kind)
            self.assertEqual((answer.state, answer.sources, answer.since, answer.until),
                             ("empty", [f"{kind}s"], NOW - 100, NOW + 100))
            self.take(event(kind, "e1"))
            self.assertEqual(self.events(kind).state, "found")
            self.take(source(f"{kind}s", [kind], "unreadable"))
            self.assertEqual(self.events(kind, resource=GATEWAY).state, "failed")

    def test_readable_again(self):
        self.take(source("logs", ["log"], "unreadable", NOW))
        self.take(source("logs", ["log"], "readable", NOW + 30))
        self.assertEqual(self.events("log").state, "failed")
        self.assertEqual(self.events("log", since=NOW + 40).state, "empty")

    def test_source_for_some_resources(self):
        self.take(source("logs", ["log"], resources=[DATABASE]))
        self.assertEqual((self.events("log").state, self.events("log", GATEWAY).state), ("empty", "failed"))

    def test_expected_readings(self):
        self.take(source("readings", ["metric"], resources=[DATABASE, "it:firewall:a"]))
        self.assertEqual(list(self.signals.expected(self.run_number)), [DATABASE])

    def test_planned_resources_are_not_expected(self):
        self.signals.resources[DATABASE]["status"] = "planned"
        self.take(source("readings", ["metric"], resources=[DATABASE]))
        self.assertEqual(self.signals.expected(self.run_number), {})


class Retention(Signal):
    def test_periods_and_kept_records(self):
        day = 86400
        for kind, days in (("metric", 30), ("log", 14), ("trace", 7), ("change", 90)):
            ages = (days - 1, days + 1, days + 2)  # kept by age, removed, kept as evidence
            items = [metric(NOW - age * day) if kind == "metric" else event(kind, f"{kind}{age}", NOW - age * day)
                     for age in ages]
            self.take(*items)
            if kind == "metric":
                at = NOW - ages[2] * day
                self.signals.keep(self.run_number, readings=[(DATABASE, "query_time", at, at)] * 2)
            else:
                found = self.events(kind, since=0).items
                self.signals.keep(self.run_number, [found[0].number])
        self.assertEqual(self.signals.expire(self.run_number), {"metric": 1, "log": 1, "trace": 1, "event": 1, "forecast": 0})
        self.assertEqual(len(self.readings()), 2)
        self.assertEqual([len(self.events(kind, since=0).items) for kind in ("log", "trace", "change")], [2, 2, 2])
        self.assertEqual(self.signals.store.rows("SELECT count(*) FROM signals_kept")[0][0], 4)

    def test_configured_period(self):
        self.change_file("analysis", lambda content: content["retention_days"].update(log=1))
        self.open()
        self.take(event("log", "old", NOW - 2 * 86400), event("log", "new"))
        self.assertEqual(self.signals.expire(self.run_number)["log"], 1)


class MetricFiles(Airport):
    def test_faulty_files(self):
        def refused(change, *items):
            self.change_file("metrics/database", change)
            self.assertEqual([values["item"] for _, values in self.problems(self.open)], list(items))

        refused(lambda content: content["query_time"].update(unit=None, interval_s=0, abnormal="odd"),
                "query_time.unit", "query_time.interval_s", "query_time.abnormal")
        refused(lambda content: content["query_time"].update(unit="ms", interval_s=15, abnormal="high",
                                                             limit={"field": "colour", "share": 1}), "query_time.limit")

    def test_unknown_type_and_settings(self):
        write_json(self.catalogue / "metrics/spaceship.json", {})
        self.change_file("analysis", lambda content: content.update(clock_ahead_s=-1))
        self.assertEqual([values["item"] for _, values in self.problems(self.open)], ["spaceship", "clock_ahead_s"])

    def test_limit_from_a_field(self):
        self.open()
        self.assertEqual(self.signals.known[DATABASE]["connections_used"].limit, 180)


class Commands(Airport):
    def events_file(self, *events):
        path = self.folder / "events.jsonl"
        path.write_text("\n".join(json.dumps(item) for item in events), encoding="utf-8")
        return str(path)

    def test_receive_evidence_quarantine_expire(self):
        self.assertIn("There is no run yet", self.run_aco("quarantine")[2])
        self.open()
        run = self.signals.start_run(NOW)
        file = self.events_file(metric(), event("change", "c1"), metric(resource="it:host:none"))
        self.assertIn("Accepted: 2\nAlready known: 0\nRejected, see aco quarantine: 1", self.run_aco("receive", file)[1])
        for language, expected in (("en", "15 Jan 2027 16:00:00 UTC+08:00, source readings: it:host:none is not in"),
                                   ("zh-CN", "2027年1月15日 16:00:00 UTC+08:00，来源 readings：it:host:none 不在")):
            self.assertIn(expected, self.run_aco("quarantine", "--lang", language)[1])
        shown = self.run_aco("evidence", DATABASE, "--since", "2027-01-15T15:00")[1]
        self.assertIn("query time: latest 12.5 ms", shown)
        self.assertIn("new setting", shown)
        self.assertIn("No readings", self.run_aco("evidence", DATABASE, "--until", "2027-01-15T15:00")[1])
        self.assertIn("Readings removed: 0", self.run_aco("expire", "--by", "Li")[1])
        self.assertEqual(json.loads(self.run_aco("expire", "--json", "--run", str(run), "--by", "Li")[1])["metric"], 0)

    def test_airport_of_an_earlier_version(self):
        self.open()
        self.signals.start_run(NOW)
        with self.graph_area.store.db as db:
            db.execute("UPDATE graph_resource SET type = 'antenna' WHERE id = ?", (GATEWAY,))
        self.assertIn("(unknown types: antenna). Load it again", self.run_aco("quarantine")[2])

    def test_refusals(self):
        self.open()
        self.signals.start_run(NOW)
        for arguments, text in ((("evidence", "it:host:none"), "it:host:none does not exist"),
                                (("evidence", DATABASE, "--since", "ten"), "ten is not a valid time"),
                                (("receive", "none.jsonl"), "not valid JSON"), (("expire", "--run", "9"), "number 9"),
                                (("quarantine", "--run", "9"), "number 9")):
            code, _, error = self.run_aco(*arguments)
            self.assertEqual(code, 1)
            self.assertIn(text, error)
