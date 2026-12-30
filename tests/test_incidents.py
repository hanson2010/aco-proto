import json

from aco.incidents import grouping
from aco.incidents.experience import suggest
from aco.incidents.ranges import normal_range
from aco.pkg import times

from .support import Airport, write_json
from .test_signals import NOW, event, source

DATABASE, GATEWAY = "it:database:fids-01", "it:gateway:flight-info"
CORE, SEARCH, LAYOUT = (f"it:application:fids-{name}" for name in ("core", "search", "layout"))
HOST, NEIGHBOUR = "it:host:a-01", "it:host:a-02"  # both in rack A01
SLOW = {"metrics": {"response_time": {"factor": 8}}}


class Feed(Airport):
    """Supplies readings of one resource by hand, one every 15 seconds."""

    def setUp(self):
        super().setUp()
        self.open()
        self.begin()

    def begin(self, resources=(HOST,)):
        self.run_number, self.now = self.signals.start_run(NOW), NOW
        self.signals.take(self.run_number, [source("readings", ["metric"], resources=list(resources))])

    def history(self, value, metric="cpu_share", days=7, resource=HOST):
        """value: function of the day and the second within two hours around the present time of day."""
        self.signals.take(self.run_number, [
            self.reading(value(day, second), metric, NOW - day * 86400 + second, resource)
            for day in range(1, days + 1) for second in range(-3600, 3600, 300)])

    def reading(self, value, metric="cpu_share", at=None, resource=HOST, quality="good"):
        return {"kind": "metric", "source": "readings", "resource": resource, "metric": metric, "unit": "%",
                "at": times.text(self.now if at is None else at), "value": value, "quality": quality}

    def feed(self, *values, memory=60, quality="good"):
        """One step for each value of the processor use; None sends nothing. memory goes on as given."""
        for value in values:
            self.signals.move_clock(self.run_number, self.now)
            items = [] if memory is None else [self.reading(memory, "memory_share")]
            items += [] if value is None else [self.reading(value, quality=quality)]
            self.signals.take(self.run_number, items)
            self.incidents.step(self.run_number, self.now)
            self.now += 15

    def alerts(self):
        return [dict(row) for row in self.incidents.store.rows(
            "SELECT * FROM incidents_alert WHERE run = ? ORDER BY number", self.run_number)]


class NormalRange(Feed):
    def range(self, metric="cpu_share"):
        return normal_range(self.signals, self.run_number, HOST, metric, self.signals.known[HOST][metric], NOW,
                            self.incidents.settings, NOW)

    def test_daily_rise(self):
        rise = lambda second: 30 + (second + 3600) / 3600 * 25
        self.history(lambda day, second: rise(second) + day % 3)
        for at in range(0, 600, 15):
            self.feed(rise(at))
        self.assertEqual(self.alerts(), [])

    def test_earlier_fault_does_not_widen_the_range(self):
        self.history(lambda day, second: 99 if day == 3 else 40 + second % 7)
        self.assertLess(self.range().high, 60)

    def test_almost_constant_metric(self):
        self.history(lambda day, second: 40)
        self.assertEqual((self.range().low, self.range().high), (None, 50))  # smallest_change is 10

    def test_too_little_history(self):
        self.history(lambda day, second: 40, days=2)
        self.assertEqual((self.range().high, self.range().usual), (90, False))
        self.feed(*[85] * 5)
        self.assertEqual(self.alerts(), [])
        self.feed(*[95] * 5)
        self.assertEqual([(item["kind"], item["high"]) for item in self.alerts()], [("over_limit", 90)])


class Alerts(Feed):
    def setUp(self):
        super().setUp()
        self.history(lambda day, second: 40)
        self.history(lambda day, second: 60, "memory_share")

    def test_spike_and_lasting_change(self):
        self.feed(40, 95, 40, 95, 95, 95, 40)
        self.assertEqual(self.alerts(), [])
        began = self.now
        self.feed(95, 95, 95)
        self.assertEqual(self.alerts(), [])
        self.feed(95, 95, 95)
        alert, = self.alerts()
        self.assertEqual((alert["kind"], alert["started"], alert["raised"], alert["ended"]),
                         ("out_of_range", began, began + 45, None))

    def test_end_and_return(self):
        self.feed(*[95] * 4, 40, 40, 40)
        self.assertIsNone(self.alerts()[0]["ended"])
        self.feed(40)
        self.assertIsNotNone(self.alerts()[0]["ended"])
        self.feed(*[95] * 4)
        alert, = self.alerts()
        self.assertEqual((alert["count"], alert["ended"]), (2, None))
        self.assertEqual(len(self.incidents.list(self.run_number)), 1)

    def test_bad_quality(self):
        self.feed(40)
        self.feed(*[95] * 5, quality="bad")
        self.assertEqual([(item["kind"], item["metric"]) for item in self.alerts()], [("missing", "cpu_share")])

    def test_silent_metric(self):
        self.feed(40, None, None, None, None)
        self.assertEqual([(item["kind"], item["metric"], item["started"]) for item in self.alerts()],
                         [("missing", "cpu_share", NOW + 15)])
        self.assertEqual(self.incidents.state(self.run_number, HOST), "unknown")
        self.feed(40)
        self.assertEqual(self.incidents.state(self.run_number, HOST), "normal")

    def test_silent_resource(self):
        self.feed(40)
        self.feed(None, None, memory=None)
        self.assertEqual(self.alerts(), [])
        self.feed(None, None, memory=None)
        self.assertEqual([(item["kind"], item["metric"]) for item in self.alerts()], [("missing", None)])
        incident = self.incidents.show(1)
        self.assertEqual(incident["affected"], [{"resource": HOST, "state": "unknown"}])
        self.assertEqual(incident["candidates"][0]["kind"], "silent")

    def test_state_without_readings_is_unknown(self):
        self.assertEqual(self.incidents.state(self.run_number, "it:rack:a01"), "unknown")
        self.feed(*[95] * 4)
        self.assertEqual(self.incidents.state(self.run_number, HOST), "abnormal")

    def test_alert_from_another_system(self):
        self.signals.take(self.run_number, [event("alert", "x1", resource=HOST)] * 2)
        self.feed(40, 40)
        self.assertEqual([(item["kind"], item["count"]) for item in self.alerts()], [("received", 1)])


class Grouping(Airport):
    def setUp(self):
        super().setUp()
        self.open()
        self.store, self.paths = self.incidents.store, self.incidents.paths

    def raised(self, *resources, at=NOW):
        numbers = [self.store.add("alert", run=1, resource=resource, metric="m", kind="out_of_range", started=at,
                                  raised=at, latest=at) for resource in resources]
        grouping.group(self.store, self.paths, 1, numbers, at, 300)
        return self.members()

    def members(self):
        return [[alert["resource"] for alert in self.store.alerts(item["number"])] for item in self.store.open(1)]

    def test_failure_path(self):
        self.assertEqual(self.raised(DATABASE, GATEWAY), [[DATABASE, GATEWAY]])

    def test_direct_common_cause(self):
        one, two = "it:switch:access-east-1", "it:switch:access-east-2"
        self.assertEqual(self.raised(one, two), [[one, two]])

    def test_distant_common_cause(self):
        conveyor = "mec:conveyor:cv-t3-001"  # both are behind transformer 1A
        self.assertIn("mec:transformer:tr-1a", self.paths.causes(HOST).keys() & self.paths.causes(conveyor).keys())
        self.assertEqual(self.raised(HOST, conveyor), [[HOST], [conveyor]])

    def test_common_location(self):
        self.assertEqual(self.raised(HOST, "it:switch:core-a"), [[HOST], ["it:switch:core-a"]])

    def test_time_gap(self):
        self.raised(DATABASE)
        self.assertEqual(self.raised(GATEWAY, at=NOW + 301), [[DATABASE], [GATEWAY]])

    def test_merge(self):
        east, west, core = "it:switch:access-east-1", "it:switch:access-west-1", "it:switch:core-a"
        self.assertEqual(self.raised(east, west), [[east], [west]])
        for item in self.store.open(1):
            self.store.update("incident", item["number"], analysis=1)
        self.assertEqual(self.raised(core), [[east, west, core]])
        self.assertEqual((self.store.incident(2)["state"], self.store.incident(2)["merged_into"]), ("merged", 1))


class Causes(Airport):
    def setUp(self):
        super().setUp()
        self.open()

    def points(self, incident, resource):
        return next(item["points"] for item in incident["candidates"] if item["resource"] == resource)

    def own(self, target=GATEWAY, senders=None, spread=(), **changes):
        """An incident from a fault that only this test uses."""
        content = changes.pop("content", SLOW)
        changes = {"changes": [], "faults": [self.fault(target, spread, **content)], **changes}
        if senders:
            changes.update(senders=senders, traces=[])
        return self.run_scenario(self.scenario(**changes))

    def test_parts_of_the_score_and_evidence(self):
        incident = self.run_scenario()
        self.assertEqual(self.points(incident, DATABASE),
                         {"explains": 0.35, "abnormal": 0.25, "first": 0.2, "logs": 0.1, "traces": 0.1})
        first, second, third = incident["candidates"]
        self.assertEqual((first["resource"], first["score"]), (DATABASE, 1))
        self.assertEqual(second["points"], {"explains": 0.087, "abnormal": 0.25, "first": 0, "logs": 0.1, "traces": 0})
        self.assertLessEqual({"reading", "log", "path", "change", "trace"}, {item["kind"] for item in first["evidence"]})
        loudest = max(incident["affected"], key=lambda item: sum(
            alert["resource"] == item["resource"] for alert in incident["alerts"]))
        self.assertEqual(loudest, {"resource": GATEWAY, "state": "abnormal"})

    def test_evidence_refers_to_stored_records(self):
        for candidate in self.run_scenario()["candidates"]:
            for item in candidate["evidence"]:
                if item["kind"] in ("log", "trace", "change"):
                    stored = self.signals.store.rows("SELECT * FROM signals_event WHERE number = ?", item["number"])
                    self.assertEqual((stored[0]["kind"], times.text(stored[0]["at"])), (item["kind"], item["at"]))
                elif item["kind"] == "reading":
                    at = int(times.parse(item["at"]).timestamp())
                    stored, = self.signals.readings(1, item["resource"], item["metric"], at, at)
                    self.assertEqual(stored.value, item["value"])
                elif item["kind"] == "path":
                    here = item["start"]
                    for step in item["steps"]:
                        entries = [entry["entry"] for end in (here, step["id"])
                                   for entry in self.graph_area.history(end)]
                        self.assertTrue({f"{here} {step['relation']} {step['id']}",
                                         f"{step['id']} {step['relation']} {here}"} & set(entries))
                        here = step["id"]

    def test_failed_query_raises_no_score(self):
        before = {item["resource"]: item["score"] for item in self.run_scenario()["candidates"]}
        incident = self.run_scenario(self.scenario(unreadable=[{"source": "logs", "at_minute": 9}]))
        first = incident["candidates"][0]
        self.assertEqual((first["resource"], first["score"], incident["confidence"]), (DATABASE, 0.9, 0.9))
        self.assertIn({"kind": "log", "state": "failed", "sources": ["logs"]}, first["checks"])
        for item in incident["candidates"]:
            self.assertLessEqual(item["score"], before.get(item["resource"], 1))

    def test_empty_query_names_source_and_window(self):
        incident = self.own()
        self.assertIn({"kind": "log", "state": "empty", "sources": ["logs"]}, incident["candidates"][0]["checks"])
        self.assertEqual((incident["since"], incident["until"]), ("2026-12-11T23:10:00Z", "2026-12-12T00:15:45Z"))
        self.assertEqual(incident["affected"], [{"resource": GATEWAY, "state": "abnormal"}])

    def test_same_reading_counts_once(self):
        incident = self.run_scenario()
        for candidate in incident["candidates"]:
            records = [json.dumps(item, sort_keys=True) for item in candidate["evidence"]]
            self.assertEqual(len(records), len(set(records)))
        many_logs = [item for item in incident["candidates"][0]["evidence"] if item["kind"] == "log"]
        self.assertGreater(len(many_logs), 1)
        self.assertEqual(self.points(incident, DATABASE)["logs"], 0.1)

    def test_unknown_cause(self):
        unreadable = [{"source": name, "at_minute": 1} for name in ("logs", "traces")]
        incident = self.own(unreadable=unreadable)
        self.assertEqual((incident["result"], incident["confidence"]), ("unknown", 0.45))
        self.assertEqual([item["state"] for item in incident["candidates"][0]["checks"]], ["failed", "failed"])
        self.assertEqual(incident["next_check"], {"check": "log", "resource": GATEWAY})

    def test_next_check_is_an_unmeasured_common_cause(self):
        silent = [{"resource": host, "at_minute": 10, "minutes": 10} for host in (HOST, NEIGHBOUR)]
        incident = self.run_scenario(self.scenario(senders=[HOST, NEIGHBOUR], traces=[], faults=[], changes=[], silent=silent))
        self.assertEqual((incident["result"], incident["next_check"]),
                         ("unknown", {"check": "inspect", "resource": "it:rack:a01"}))

    def two_services(self):
        logs = [{"every_s": 10, "level": "error", "text": "slow"}]
        first = self.fault(CORE, [{"steps": 1, "types": ["gateway"], "delay_s": 20, **SLOW}], **SLOW, logs=logs)
        return [first, {**first, "target": SEARCH, "spread": False}]

    def test_two_similar_candidates_need_a_person(self):
        incident = self.run_scenario(self.scenario(changes=[], faults=self.two_services()))
        self.assertEqual({item["resource"] for item in incident["candidates"][:2]}, {CORE, SEARCH})
        self.assertEqual((incident["result"], incident["confidence"]), ("to_confirm", 0.57))

    def test_normal_resource_is_no_candidate(self):
        incident = self.run_scenario(self.scenario(changes=[], faults=self.two_services()))
        self.assertIn(DATABASE, self.incidents.paths.causes(CORE))
        self.assertNotIn(DATABASE, [item["resource"] for item in incident["candidates"]])

    def test_trigger(self):
        incident = self.run_scenario()
        self.assertEqual((incident["trigger"]["state"], incident["trigger"]["change"]["resource"]), ("found", DATABASE))
        self.assertEqual(incident["candidates"][0]["resource"], DATABASE)
        unrelated = {"at_minute": 9, "resource": "it:application:maintenance", "text": "更新"}
        for changes, unreadable, state in (([], [], "none"), ([unrelated], [], "none"),
                                           ([], [{"source": "changes", "at_minute": 5}], "unknown")):
            incident = self.run_scenario(self.scenario(changes=changes, unreadable=unreadable))
            self.assertEqual((incident["trigger"]["state"], incident["trigger"]["change"]), (state, None))
            self.assertEqual((incident["trigger"]["sources"], incident["confidence"]), (["changes"], 1))

    def test_kind_of_cause(self):
        self.assertEqual(self.run_scenario()["candidates"][0]["kind"], "degraded")
        self.assertEqual(self.run_scenario("load-peak")["candidates"][0]["kind"], "overloaded")

    def test_failed_needs_a_record_that_says_so(self):
        self.change_file("metrics/host", lambda content: content.update(running={
            "name": "运行", "unit": "count", "interval_s": 15, "abnormal": "low", "smallest_change": 0.5, "shows": "state"}))
        self.change_file("usual", lambda content: content["host"]["metrics"].update(
            running={"usual": 1, "daily": 0, "noise": 0}))
        self.open()
        incident = self.own(HOST, senders=[HOST], content={"metrics": {"running": {"to": 0}}})
        self.assertEqual(incident["candidates"][0]["kind"], "failed")

    def test_repeated_analysis(self):
        incident = self.run_scenario()
        stored = {name: incident[name] for name in ("confidence", "result", "next_check")}
        order = [(item["resource"], item["score"], item["kind"]) for item in incident["candidates"]]
        late = [event("log", f"late-{number}", int(times.parse("2026-12-12T00:11:00Z").timestamp()), source="logs",
                      resource=CORE) for number in range(3)]
        late += [event("change", "late", int(times.parse("2026-12-12T00:09:00Z").timestamp()), source="changes",
                       resource=DATABASE)]
        self.assertEqual(self.signals.take(1, late)["accepted"], 4)
        again = self.incidents.repeat(1)
        self.assertEqual({name: again[name] for name in stored}, stored)
        self.assertEqual([(item["resource"], item["score"], item["kind"]) for item in again["candidates"]], order)
        self.assertEqual(again["trigger"]["change"]["number"], incident["trigger"]["change"]["number"])

    def test_later_alert_joins_without_changing_the_causes(self):
        late = {"resource": "it:application:announcements", "at_minute": 15.9, "text": "告警"}
        incident = self.run_scenario(self.scenario(alerts=[late]))
        self.assertEqual((len(incident["alerts"]), incident["until"]), (12, "2026-12-12T00:15:45Z"))
        incident = self.run_scenario(self.scenario(alerts=[{**late, "at_minute": 15.5}]))
        self.assertEqual(len(incident["alerts"]), 13)


class Decisions(Airport):
    def setUp(self):
        super().setUp()
        self.open()

    def test_similar_incidents(self):
        self.run_scenario()
        self.assertEqual(self.run_scenario()["similar"], [])  # the earlier one is still open
        self.incidents.close(1, "Zhao")
        similar, = self.run_scenario()["similar"]
        self.assertEqual((similar["number"], similar["cause_type"], similar["cause_kind"], similar["share"]),
                         (1, "database", "degraded", 1))
        self.assertIn(["database", "connections_used"], similar["alerts"])
        self.assertEqual(similar["origin"], "unconfirmed")
        self.assertEqual(self.run_scenario("load-peak")["similar"], [])

    def test_evidence_against(self):
        first, second, _ = self.run_scenario()["candidates"]
        self.assertEqual(first["against"], [])
        unexplained, = second["against"]
        self.assertEqual((unexplained["kind"], unexplained["count"], len(unexplained["resources"])), ("unexplained", 3, 3))
        self.assertIn(DATABASE, unexplained["resources"])
        stored = {alert["number"]: alert["resource"] for alert in self.incidents.show(1)["alerts"]}
        self.assertEqual({stored[number] for number in unexplained["alerts"]}, set(unexplained["resources"]))
        # the database fails two minutes after the core service that depends on it
        core = self.fault(CORE, minutes=20, **SLOW)
        later = {"fault": "connection-leak", "target": DATABASE, "at_minute": 12, "minutes": 10}
        incident = self.run_scenario(self.scenario(changes=[], faults=[core, later]))
        database = next(item for item in incident["candidates"] if item["resource"] == DATABASE)
        found = [item for item in database["against"] if item["kind"] == "later"]
        self.assertEqual(found[0]["resource"], CORE)
        self.assertLess(found[0]["at"], found[0]["own"])
        self.assertEqual(incident["confidence"], self.incidents.repeat(incident["number"])["confidence"])

    def test_ruled_out_only_on_normal_readings(self):
        incident = self.run_scenario()
        out = {item["resource"]: item for item in incident["ruled_out"]}
        self.assertIn(HOST, out)
        self.assertEqual({item["metric"] for item in out[HOST]["readings"]}, {"cpu_share", "memory_share"})
        self.assertNotIn(HOST, [item["resource"] for item in incident["candidates"]])
        self.assertIn("Ruled out: host-a-01 (it:host:a-01), readings normal at", self.run_aco("incident", "1")[1])
        points = self.signals.intake.points
        window = [int(times.parse(incident[name]).timestamp()) for name in ("since", "until")]
        self.signals.store.db.execute("UPDATE signals_reading SET quality = 2 WHERE point = ? AND at = "
                                      "(SELECT max(at) FROM signals_reading WHERE point = ?1 AND at BETWEEN ? AND ?)",
                                      (points[HOST, "cpu_share"], *window))
        self.signals.store.db.execute("DELETE FROM signals_reading WHERE point = ? AND at BETWEEN ? AND ?",
                                      (points["it:host:b-01", "memory_share"], *window))
        again = [item["resource"] for item in self.incidents.repeat(1)["ruled_out"]]
        self.assertNotIn(HOST, again)  # one bad reading
        self.assertNotIn("it:host:b-01", again)  # readings missing
        self.assertIn("it:switch:core-a", again)

    def test_agreement_with_the_ranking(self):
        self.run_scenario()
        for resource, agreement in ((DATABASE, "first"), (CORE, "other"), (HOST, "outside")):
            self.incidents.confirm_cause(1, resource, "Zhao")
            self.assertEqual(self.incidents.show(1)["confirmed"]["agreement"], agreement)
        self.incidents.confirm_cause(1, CORE, "Zhao")
        # a later analysis that ranks the core service first leaves the recorded agreement as it was
        store = self.incidents.store
        row, = store.rows("SELECT a.number, a.content FROM incidents_analysis a JOIN incidents_incident i"
                          " ON i.analysis = a.number WHERE i.number = 1")
        content = json.loads(row["content"])
        content["candidates"].sort(key=lambda item: item["resource"] != CORE)
        store.db.execute("UPDATE incidents_analysis SET content = ? WHERE number = ?", (json.dumps(content), row["number"]))
        self.assertEqual(self.incidents.show(1)["candidates"][0]["resource"], CORE)
        self.assertEqual(self.incidents.show(1)["confirmed"]["agreement"], "other")
        self.assertIn("another possible cause than the first-ranked", self.run_aco("incident", "1")[1])
        self.incidents.confirm_cause(1, DATABASE, "Zhao")  # now second in that analysis
        self.incidents.close(1, "Zhao")
        similar, = self.run_scenario()["similar"]
        self.assertEqual(similar["origin"], "against")
        self.assertIn("Its cause was confirmed against the scoring", self.run_aco("incident", "2")[1])

    def test_earlier_cause_only_agreed(self):
        self.run_scenario()
        self.incidents.confirm_cause(1, DATABASE, "Zhao")
        self.incidents.close(1, "Zhao")
        similar, = self.run_scenario()["similar"]
        self.assertEqual(similar["origin"], "agreed")
        self.assertIn("Its cause was confirmed by choosing the first-ranked cause", self.run_aco("incident", "2")[1])

    def test_calculated_cause(self):
        ranked = [{"resource": name, "kind": "degraded", "score": score} for name, score in ((CORE, 0.6), (DATABASE, 0.5))]

        def found(*cases, out=()):
            result = suggest(ranked, out, [{"number": number, "resource": name, "share": 1} for number, name in enumerate(cases, 1)])
            return result["cause"], result["score"], result["same"], result["alike"]

        self.assertEqual(found(), (CORE, 0.6, [], []))  # only the ranking
        self.assertEqual(found(DATABASE), (DATABASE, 0.67, [1], []))
        self.assertEqual(found(DATABASE, CORE, CORE), (CORE, 0.64, [2, 3], []))
        self.assertEqual(found("it:database:other"), (DATABASE, 0.5, [], [1]))
        self.assertEqual(found(HOST, HOST), (HOST, 0.5, [1, 2], []))  # nobody ranked it, but people found it twice
        self.assertEqual(found(HOST, HOST, out=[HOST]), (CORE, 0.3, [], []))  # measured and normal now

    def test_calculated_cause_from_earlier_incidents(self):
        self.run_scenario()
        self.assertEqual(self.incidents.suggestion(1)["cases"], 0)
        self.assertIsNotNone(self.incidents.suggestion(1)["changed"])
        self.incidents.close(1, "Zhao")
        self.run_scenario()
        self.assertEqual(self.incidents.suggestion(2)["cases"], 0)  # nobody confirmed the earlier cause
        self.incidents.confirm_cause(2, CORE, "Zhao")
        self.assertIsNone(self.incidents.suggestion(2))
        self.incidents.close(2, "Zhao")
        self.run_scenario()
        found = self.incidents.suggestion(3)
        self.assertEqual(found["cases"], 1)
        self.assertEqual(self.incidents.show(3)["candidates"][0]["resource"], DATABASE)  # the ranking stays as it is

    def test_confirm_and_close(self):
        self.run_scenario()
        self.incidents.confirm_cause(1, "it:host:a-01", "Zhao")
        shown = self.incidents.show(1)
        self.assertEqual(shown["confirmed"], {"cause": "it:host:a-01", "kind": "degraded", "by": "Zhao",
                                              "at": "2026-12-12T00:25:00Z", "agreement": "outside"})
        self.assertEqual(shown["candidates"][0]["resource"], DATABASE)
        self.incidents.close(1, "Sun")
        self.assertEqual((self.incidents.show(1)["state"], self.incidents.show(1)["closed_by"]), ("closed", "Sun"))
        for call in (lambda: self.incidents.close(1, "Zhao"), lambda: self.incidents.confirm_cause(1, DATABASE, "Zhao")):
            self.assertEqual(self.problems(call)[0][0], "refused.incident_closed")

    def test_refusals(self):
        self.change_file("scenarios/configuration-fault", lambda content: content["faults"][0].update(minutes=None))
        self.run_scenario()
        ended = self.signals.run(1)["ended"]
        self.assertEqual(ended, self.signals.run(1)["now"])
        self.signals.store.db.execute("UPDATE signals_run SET ended = NULL")  # as if the run could still go on
        [(key, found)] = self.problems(self.incidents.close, 1, "Zhao")
        self.assertEqual((key, found["number"], found["count"]), ("refused.alerts_active", "1", 12))
        self.assertIn(DATABASE, found["resources"])  # the pages link to them
        self.assertEqual(self.incidents.why_not_close(1), [(key, found)])  # known in advance, with the same reasons
        self.assertIn("Cannot be closed yet: Incident 1 still has active alerts: 12.", self.run_aco("incident", "1")[1])
        self.assertEqual(self.problems(self.incidents.close, 1, " ")[0][0], "refused.no_name")
        self.assertEqual(self.problems(self.incidents.close, 7, "Zhao")[0][0], "refused.unknown_incident")
        self.assertEqual(self.problems(self.incidents.confirm_cause, 1, "it:host:none", "Zhao")[0][0],
                         "refused.unknown_resource")
        # no readings can end the alerts of a run that has ended: closing the incident ends them
        self.signals.end(1)
        self.assertEqual(self.incidents.why_not_close(1), [])
        self.assertNotIn("Cannot be closed", self.run_aco("incident", "1")[1])
        self.incidents.close(1, "Zhao")
        self.assertEqual({(alert["ended"], alert["ended_by"]) for alert in self.incidents.show(1)["alerts"]
                          if alert["ended_by"]}, {(times.text(ended), "run_ended")})
        self.assertIn("the run had ended", self.run_aco("incident", "1")[1])

    def test_settings_are_checked(self):
        write_json(self.catalogue / "analysis.json", {})
        self.assertIn(("refused.bad_type_file", {"file": "analysis.json", "item": "points.logs"}),
                      self.problems(type(self.incidents), self.database, self.catalogue, self.graph_area, self.signals))
