import json
import sqlite3

from aco.incidents.priority import priority
from aco.pkg import times

from .support import write_json
from .test_actions import CORE, CONVEYOR, DATABASE, GATEWAY, Recovery
from .test_incidents import HOST, Feed
from .test_signals import NOW, event, source

DISPLAY = "it:application:fids-display"
EAST, WEST, HALLS = (f"apt:service:flight-displays-{name}" for name in ("east", "west", "halls"))
WEBSITE = "apt:service:airport-website"
DAY = 86400


class Levels(Recovery):
    @staticmethod
    def level(services, highest="P0", short=(), urgent=False, safety=False):
        found, reasons = priority(services, [{"criticality": highest, "safety_critical": safety}], short, urgent)
        return found, [item["rule"] for item in reasons]

    def test_base_levels(self):
        self.assertEqual(self.level({EAST: ("P0", True)}), ("P0", ["failing"]))
        self.assertEqual(self.level({EAST: ("P0", False)}), ("P1", ["at_risk"]))
        self.assertEqual(self.level({EAST: ("P0", False)}, "P2"), ("P2", ["at_risk"]))
        self.assertEqual(self.level({EAST: ("P1", True), WEST: ("P0", False)}, "P1")[0], "P1")
        self.assertEqual(self.level({EAST: ("P3", False)}, "P3")[0], "P3")
        self.assertEqual(self.level({}, "P2"), ("P3", ["no_service"]))

    def test_resources_of_the_sample_airport(self):
        for resource, failing, expected in ((GATEWAY, [EAST], "P0"), (CORE, [], "P1"), ("mec:conveyor:cv-t3-012", [], "P1"),
                                            ("it:display:east-01", [], "P2"), ("it:application:test", [], "P3")):
            services = {service: (criticality, service in failing)
                        for service, criticality in self.incidents.services_of(resource).items()}
            self.assertEqual(priority(services, [self.signals.resources[resource]], (), False)[0], expected, resource)

    def test_rules_that_raise(self):
        services = {EAST: ("P0", False)}
        self.assertEqual(self.level(services, short=[EAST]), ("P0", ["at_risk", "allowance"]))
        self.assertEqual(self.level(services, short=[WEST]), ("P1", ["at_risk"]))
        self.assertEqual(self.level({}, "P2", urgent=True), ("P0", ["no_service", "undo_failed"]))
        self.assertEqual(self.level({}, "P2", safety=True), ("P1", ["no_service", "safety"]))

    def test_both_scenarios(self):
        self.start()
        self.start("load-peak")
        found = [self.incidents.show(number) for number in (1, 2)]
        self.assertEqual([item["priority"] for item in found], ["P0", "P1"])
        self.assertEqual(found[0]["why"][0], {"rule": "failing", "service": EAST, "level": "P0", "gives": "P0"})
        self.assertEqual({item["rule"] for item in found[1]["why"]}, {"at_risk"})

    def test_priority_never_falls(self):
        self.actions.set_mode("advice", "Li")
        self.start()  # the fault ends by itself
        shown = self.incidents.show(1)
        self.assertEqual((shown["priority"], {item["state"] for item in shown["services"]}), ("P0", {"at_risk"}))


class Services(Feed):
    """Supplies the measurements of the flight displays by hand."""

    def setUp(self):
        super().setUp()
        self.change_file("targets", lambda content: [
            content["services"][service].update(measured_by=[GATEWAY, DISPLAY]) for service in (EAST, WEST, HALLS)])
        self.again()
        self.begin((GATEWAY, DISPLAY))

    def readings(self, at, slow=False, errors=0, only=(GATEWAY, DISPLAY)):
        for resource in only:
            value = 2000 if slow and resource == GATEWAY else 100
            yield {**self.reading(value, "response_time", at, resource), "unit": "ms"}
            yield self.reading(errors, "error_share", at, resource)

    def minutes(self, count, slow=lambda second: False, **values):
        """Goes on for some minutes. The gateway answers slowly when slow(second) is true."""
        for _ in range(count * 4):
            self.signals.move_clock(self.run_number, self.now)
            self.signals.take(self.run_number, list(self.readings(self.now, slow((self.now - NOW) % 60), **values)))
            self.incidents.step(self.run_number, self.now)
            self.now += 15

    def summary(self, service=EAST):
        return next(item for item in self.incidents.services(self.run_number) if item["service"] == service)

    def test_allowance(self):
        found = self.summary()
        self.assertEqual((found["target"], found["allowance"], found["remaining"], found["missed"]),
                         (99.95, 21.6, 21.6, False))

    def test_seven_slow_minutes(self):
        self.minutes(3)
        self.minutes(7, lambda second: True)
        self.minutes(4)
        found = self.summary()
        self.assertEqual((found["used"], found["remaining"], found["unknown"], found["incidents"]), (7, 14.6, 0, [1]))
        other = self.summary("apt:service:announcements")  # nothing measures it here
        self.assertEqual((other["unknown"], other["measured"], other["used"]), (found["measured"], 0, 0))

    def test_what_makes_a_minute_unavailable(self):
        self.minutes(1, lambda second: second == 0)
        self.minutes(1, lambda second: second < 30)
        self.minutes(1, errors=20)
        self.minutes(2)
        self.assertEqual(self.summary()["used"], 2)  # half of the minute and errors, but not one slow reading

    def test_silence_is_unknown(self):
        self.minutes(1)
        self.minutes(2, only=())
        self.minutes(2, only=(GATEWAY,))
        self.minutes(2)
        found = self.summary()
        self.assertEqual((found["unknown"], found["used"]), (4, 0))
        self.assertEqual(self.summary(WEBSITE)["unknown"], 2)  # it needs only the gateway

    def test_late_readings_count(self):
        self.minutes(1)
        self.minutes(1, only=())
        self.signals.move_clock(self.run_number, self.now)
        self.signals.take(self.run_number, [item for second in (0, 15, 30, 45)
                                            for item in self.readings(NOW + 60 + second)])
        self.minutes(2)
        self.assertEqual(self.summary()["unknown"], 0)

    def test_resource_that_only_has_to_send(self):
        """A switch has no metric of the service, but without its data nobody knows about the displays behind it."""
        switch = "it:switch:dist-east"
        self.change_file("targets", lambda content: content["services"][EAST].update(measured_by=[GATEWAY, switch]))
        self.again()
        self.begin((GATEWAY, switch))
        for minute in range(6):
            for second in (0, 15, 30, 45):
                self.signals.move_clock(self.run_number, self.now)
                self.signals.take(self.run_number, [*self.readings(self.now, only=(GATEWAY,)), *(
                    [{**self.reading(0, "port_errors", resource=switch), "unit": "1/min"}] if minute < 2 else [])])
                self.incidents.step(self.run_number, self.now)
                self.now += 15
        found = self.summary()
        self.assertEqual((found["measured"], found["unknown"], found["used"]), (2, 2, 0))

    def first_day(self):
        """Moves the beginning of the period so that the run is on its first day."""
        self.incidents.availability.begin_of_periods = NOW - 36000

    def test_half_used_on_the_first_day(self):
        self.first_day()
        self.incidents.begin(self.run_number, {EAST: 10.8})
        found = self.summary()
        self.assertEqual((found["used"], found["used_before"], found["runs_out"], found["missed"]),
                         (10.8, 10.8, times.text(NOW - 36000 + 2 * DAY), False))

    def test_missed_target(self):
        self.incidents.begin(self.run_number, {EAST: 20})
        self.minutes(2)
        self.minutes(3, lambda second: True)
        self.minutes(2)
        found = self.summary()
        self.assertEqual((found["missed"], found["remaining"], found["runs_out"], found["incidents"]), (True, 0, None, [1]))
        self.assertIn(EAST, self.incidents.availability.short(self.run_number))

    def test_warning_without_an_incident(self):
        self.first_day()
        self.incidents.begin(self.run_number, {EAST: 20, WEST: 20, HALLS: 0.1})
        self.minutes(5)
        found = [item for item in self.graph_area.people.sent(run=self.run_number)
                 if item["reason"].startswith("allowance")]
        self.assertEqual([item["person"] for item in found], ["Qian", "Sun", "Zhao"])  # one message for both services
        key, values = next(item["text"] for item in self.graph_area.people.messages("Zhao")
                           if item["number"] == found[-1]["number"])
        self.assertEqual((key, len(values["services"])), ("message.allowance", 2))

    def sorted_bags(self, good, every):
        conveyor, service = CONVEYOR, WEBSITE
        write_json(self.catalogue / "metrics/conveyor.json", {name: {
            "name": "数量", "unit": "count", "interval_s": 60, "abnormal": "both", "smallest_change": 1}
            for name in ("sorted", "bags")})
        self.change_file("targets", lambda content: content["services"].update({service: {
            "target": 99.5, "share": {"resource": conveyor, "good": "sorted", "all": "bags"}}}))
        self.again()
        self.begin((conveyor,))
        self.signals.take(self.run_number, [{**self.reading(value, name, resource=conveyor), "unit": "count"}
                                            for name, value in (("sorted", good), ("bags", every))])
        found = self.summary(service)
        return found["share"], found["missed"]

    def test_share(self):
        self.assertEqual(self.sorted_bags(994, 1000), (99.4, True))

    def test_share_without_values(self):
        self.assertEqual(self.sorted_bags(0, 0), (None, False))

    def test_faulty_targets(self):
        original = (self.catalogue / "targets.json").read_text(encoding="utf-8")
        for change, item in (({"target": 100}, "target"), ({"period_days": 0}, "period_days"), ({"metrics": []}, "metrics"),
                             ({"services": {EAST: {}}}, EAST), ({"services": {DATABASE: {"measured_by": [HOST]}}}, DATABASE),
                             ({"services": {EAST: {"measured_by": [HOST], "goal": 1}}}, EAST)):
            self.change_file("targets", lambda content: content.update(change))
            (_, values), = self.problems(type(self.incidents), self.database, self.catalogue, self.graph_area, self.signals)
            self.assertEqual(values["item"], item)
            (self.catalogue / "targets.json").write_text(original, encoding="utf-8")


class Repeated(Feed):
    def usual(self):
        self.history(lambda day, second: 40 + (day + second // 300) % 5)

    def sent(self, person="Zhao"):
        return [item["reason"].split(":")[0] for item in self.graph_area.people.sent(run=self.run_number)
                if item["person"] == person]

    def test_fifty_times(self):
        self.signals.take(self.run_number, [source("alerts", ["alert"])])
        for number in range(50):
            self.signals.take(self.run_number, [event("alert", f"x{number}", self.now, resource=HOST)])
            self.feed(40, 40)
        alert, = self.alerts()
        self.assertEqual((alert["count"], alert["started"], alert["latest"]), (50, NOW, NOW + 49 * 30))
        self.assertEqual(self.sent().count("new"), 1)

    def returned(self, pause):
        self.usual()
        self.feed(*[90] * 8, *[40] * 6)
        self.incidents.close(1, "Zhao")
        # Readings go on during the pause.
        self.feed(*[40] * (pause // 15), *[90] * 5)
        return self.incidents.list(self.run_number)

    def test_soon_after_the_end(self):
        found, = self.returned(600)
        shown = self.incidents.show(1)
        self.assertEqual((found["state"], shown["again"], shown["closed_by"]), ("open", 1, None))
        self.assertEqual(shown["alerts"][0]["count"], 2)
        self.assertIn("again", [item["kind"] for item in shown["events"]])
        self.assertIn("again", self.sent())

    def test_much_later(self):
        first, second = sorted(self.returned(2400), key=lambda item: item["number"])
        self.assertEqual((first["state"], second["state"]), ("closed", "open"))
        self.assertEqual(self.incidents.show(2)["earlier"], 1)

    def test_unstable(self):
        self.usual()
        self.feed(40, *[90, 90, 40, 40] * 5)  # 10 crossings in 5 minutes, none of them longer than 15 seconds
        alert, = self.alerts()
        self.assertEqual((alert["unstable"], alert["count"], alert["ended"]), (1, 5, None))
        self.feed(*[90, 40] * 4, *[40] * 38)
        self.assertIsNone(self.alerts()[0]["ended"])
        self.feed(*[40] * 5)
        alert, = self.alerts()
        self.assertIsNotNone(alert["ended"])
        self.assertTrue(self.incidents.show(1)["alerts"][0]["unstable"])

    def test_few_crossings_raise_nothing(self):
        self.usual()
        self.feed(40, *[90, 90, 40, 40] * 4, *[40] * 40, *[90, 90, 40, 40])
        self.assertEqual(self.alerts(), [])


class Silent(Feed):
    def test_metric_that_never_came(self):
        self.begin((GATEWAY,))
        self.signals.take(self.run_number, [source("readings", ["metric"], resources=[GATEWAY])])
        for _ in range(8):
            self.signals.move_clock(self.run_number, self.now)
            self.signals.take(self.run_number, [{**self.reading(100, "response_time", resource=GATEWAY), "unit": "ms"}])
            self.incidents.step(self.run_number, self.now)
            self.now += 15
        self.assertEqual({item["kind"] for item in self.alerts()}, {"missing"})
        self.assertTrue(self.incidents.show(1)["candidates"])

    def test_nothing_arrives_through_a_resource(self):
        point = "it:switch:core-a"
        conveyors = [f"mec:conveyor:cv-t3-{number:03}" for number in range(1, 13)]
        self.assertLessEqual({point, *conveyors}, set(self.signals.resources))
        write_json(self.catalogue / "metrics/conveyor.json", {"speed": {
            "name": "速度", "unit": "m/s", "interval_s": 15, "abnormal": "low", "smallest_change": 0.2}})
        self.again()
        self.begin(conveyors)
        self.signals.take(self.run_number, [{**source("readings", ["metric"], resources=conveyors), "point": point}])

        def steps(count, sending):
            for _ in range(count):
                self.signals.move_clock(self.run_number, self.now)
                self.signals.take(self.run_number, [{**self.reading(2, "speed", resource=item), "unit": "m/s"}
                                                    for item in sending])
                self.incidents.step(self.run_number, self.now)
                self.now += 15

        steps(2, conveyors)
        steps(5, [])
        alert, = self.alerts()
        self.assertEqual((alert["resource"], alert["kind"], len(json.loads(alert["behind"]))), (point, "missing", 12))
        self.assertEqual({self.incidents.state(self.run_number, item) for item in conveyors}, {"unknown"})
        shown = self.incidents.show(1)
        self.assertEqual({item["state"] for item in shown["affected"] if item["resource"] in conveyors}, {"unknown"})
        self.assertEqual((shown["noise"]["received"], shown["noise"]["combined"]), (13, 1))
        steps(6, conveyors[1:])  # all but one send again
        self.assertEqual([(item["resource"], item["ended"] is None) for item in self.alerts()],
                         [(point, False), (conveyors[0], True)])
        self.assertEqual([self.incidents.state(self.run_number, item) for item in conveyors[:2]], ["unknown", "normal"])

    def test_silent_resource_before_others(self):
        self.begin((GATEWAY, CORE, DATABASE))
        self.feed(*[None] * 5, memory=None)
        alert, = self.alerts()
        self.assertEqual((alert["resource"], sorted(json.loads(alert["behind"]))), (DATABASE, sorted([CORE, GATEWAY])))
        self.assertEqual(self.incidents.show(1)["candidates"][0]["resource"], DATABASE)


class Maintenance(Feed):
    def announce(self, *resources, until=600):
        return self.incidents.announce(resources or [HOST], NOW - 60, NOW + until, "更换硬盘", "Zhao")

    def abnormal(self, steps):
        self.history(lambda day, second: 40 + (day + second // 300) % 5)
        self.feed(*[90] * steps)

    def test_recorded_without_a_message(self):
        self.announce()
        self.abnormal(8)
        self.feed(*[40] * 60)
        alert, = self.alerts()
        self.assertEqual((alert["incident"], alert["maintenance"]), (None, 1))
        self.assertEqual((self.incidents.list(self.run_number), self.graph_area.people.sent()), ([], []))
        self.assertEqual(self.incidents.noise(self.run_number)["maintenance"], 1)

    def test_still_abnormal_at_the_end(self):
        self.announce()
        self.abnormal(40)
        self.assertEqual(self.incidents.list(self.run_number), [])
        self.feed(*[90] * 8)
        found, = self.incidents.list(self.run_number)
        self.assertEqual((found["state"], found["alerts"]), ("open", 1))
        self.assertTrue(self.graph_area.people.sent())

    def test_ended_early(self):
        number = self.announce()
        self.abnormal(8)
        self.incidents.end_maintenance(number, "Zhao")
        self.feed(90)
        self.assertEqual(len(self.incidents.list(self.run_number)), 1)
        self.assertEqual(self.problems(self.incidents.end_maintenance, number, "Zhao")[0][0], "refused.no_maintenance")

    def test_postponed_in_an_earlier_version(self):
        """Maintenance that an earlier version let wait for a crowd counts at its announced time."""
        self.incidents.store.update("maintenance", self.announce(), held=1, planned="[0, 1]", postponed_by="Zhao")
        self.abnormal(6)
        self.assertEqual(self.incidents.list(self.run_number), [])

    def test_other_resources_are_treated_as_usual(self):
        self.announce("it:host:a-02")
        self.abnormal(6)
        self.assertEqual(len(self.incidents.list(self.run_number)), 1)

    def test_effect_on_a_resource_that_was_not_named(self):
        since = int(times.parse("2026-12-12T08:00:00+08:00").timestamp())
        self.incidents.announce([DATABASE], since, since + 1800, "索引维护", "Zhao")
        found = self.run_scenario()
        self.assertNotIn(DATABASE, [item["resource"] for item in found["alerts"]])
        self.assertEqual([item["resources"] for item in found["maintenance"]], [[DATABASE]])
        self.assertEqual(found["priority"], "P0")

    def test_refusals(self):
        for arguments, key in (((["x"], 0, 1, "x"), "refused.unknown_resource"), (([HOST], 1, 1, "x"), "refused.bad_span"),
                               (([HOST], 0, 1, " "), "refused.no_note")):
            self.assertEqual(self.problems(self.incidents.announce, *arguments, "Zhao")[0][0], key)


class Messages(Recovery):
    def reasons(self, run, person="Zhao"):
        """Kind and priority of each message."""
        return [":".join(item["reason"].split(":")[::3]) for item in self.graph_area.people.sent(run=run)
                if item["person"] == person]

    def test_one_message_for_the_configuration_fault(self):
        for seed in (1, 2, 3):
            run = self.start(seed=seed)["run"]
            self.actions.approve(self.actions.waiting(run)[0], "Zhao")
            self.simulation.go_on()
            number = self.incidents.list(run)[0]["number"]
            self.assertEqual([self.reasons(run, name) for name in ("Zhao", "Sun", "Qian", "Li", "Chen")], [["new:P0"]] * 3 + [[]] * 2)
            noise = self.incidents.show(number)["noise"]
            self.assertEqual((noise["received"], noise["incidents"], noise["messages"], noise["people"],
                              noise["escalations"]), (12, 1, 3, 3, 0))

    def test_own_language_and_read_messages(self):
        self.graph_area.people.set_own("Sun", language="zh-CN")
        self.start()
        self.assertRegex(self.run_aco("messages", "--by", "Sun")[1], "[一-鿿]{2}.*事件")
        first = self.run_aco("messages")[1]
        self.assertIn("P0", first)
        self.assertNotIn("P0", self.run_aco("messages")[1])
        self.assertIn("P0", self.run_aco("messages", "--all")[1])

    def test_choices(self):
        self.incidents.choose("Chen", services=[EAST])
        self.incidents.choose("Sun", systems=["MEC"])
        self.incidents.choose("Zhao", priorities=["P1"])
        self.start()
        self.assertEqual([self.reasons(1, name) for name in ("Qian", "Sun", "Zhao", "Chen")],
                         [["new:P0"], [], [], ["new:P0"]])

    def test_nobody_chose_it(self):
        for name in ("Zhao", "Sun", "Qian"):
            self.incidents.choose(name, priorities=[])
        self.start()
        self.assertEqual([self.reasons(1, name) for name in ("Zhao", "Sun", "Qian", "Li")], [["new:P0"], ["new:P0"], [], []])

    def later(self):
        now = self.signals.run(1)["now"] + 5
        self.signals.move_clock(1, now)
        self.incidents.step(1, now)
        return self.reasons(1, "Zhao")

    def test_higher_priority(self):
        self.start("load-peak")
        self.incidents.mark_urgent(1)
        # nobody has taken it for longer than a P0 may wait
        self.assertEqual(self.later(), ["new:P1", "higher:P0", "escalated:P0"])
        self.assertEqual(self.later(), ["new:P1", "higher:P0", "escalated:P0"])

    def test_first_safety_critical_resource(self):
        self.start("load-peak")
        lights = "mec:light-circuit:runway-edge"
        self.assertTrue(self.signals.resources[lights]["safety_critical"])
        self.incidents.store.add("alert", run=1, resource=lights, metric=None, kind="received", started=0, raised=0,
                                 latest=0, incident=1)
        self.assertEqual(self.later(), ["new:P1", "safety:P1"])

    def test_escalation(self):
        self.actions.set_mode("advice", "Li")
        self.start()
        self.assertEqual([self.reasons(1, name) for name in ("Zhao", "Sun", "Qian", "Chen", "Li")],
                         [["new:P0", "escalated:P0"]] * 2 + [["new:P0", "order"], ["escalated_duty:P0"], []])
        self.assertEqual([(item["to"], item["minutes"]) for item in self.incidents.show(1)["events"] if item["kind"] == "escalated"],
                         [("supervisor", 5), ("duty-manager", 10)])
        self.assertEqual(self.incidents.noise(1)["escalations"], 3)

    def test_time_to_take_depends_on_the_priority(self):
        for minutes, escalated in ((3, True), (60, False)):
            self.change_file("priorities", lambda content: content["take_minutes"].update(P1=minutes))
            self.again()
            run = self.start("load-peak")["run"]
            while self.simulation.runs()[-1]["state"] == "waiting":
                self.simulation.go_on()
            self.assertEqual("escalated:P1" in self.reasons(run), escalated)

    def test_taken(self):
        for take in (lambda: self.incidents.take(self.number, "Zhao"),
                     lambda: self.incidents.confirm_cause(self.number, DATABASE, "Zhao"),
                     lambda: self.actions.reject(self.actions.waiting(self.run_number)[0], "x", "Zhao")):
            self.run_number = self.start()["run"]
            self.number = self.incidents.list(self.run_number)[0]["number"]
            take()
            while self.simulation.runs()[-1]["state"] == "waiting":
                self.simulation.go_on()
            self.assertEqual(self.reasons(self.run_number), ["new:P0"])
            self.assertIsNotNone(self.incidents.show(self.number)["taken_at"])
        self.assertEqual(self.problems(self.incidents.take, 1, "Zhao"),
                         [("refused.incident_taken", {"number": "1", "person": "Zhao"})])

    def test_records_cannot_be_changed(self):
        self.start()
        for statement in ("UPDATE incidents_event SET at = 1", "DELETE FROM incidents_event"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.incidents.store.db.execute(statement)


class Escalation(Recovery):
    """Engineer, supervisor, duty manager: who is told of what nobody did in time, and who may do it then."""

    def reasons(self, name):
        return [item["reason"].split(":")[0] for item in self.graph_area.people.sent(run=1) if item["person"] == name]

    def later(self, minutes):
        """The time goes on while nobody does anything."""
        now = self.signals.run(1)["now"] + 60 * minutes
        self.signals.move_clock(1, now)
        self.incidents.step(1, now)
        self.actions._tell_of_orders(1, now)

    def test_incident_nobody_takes(self):
        self.start()
        calls = (lambda who: self.incidents.take(1, who), lambda who: self.incidents.confirm_cause(1, DATABASE, who),
                 lambda who: self.actions.approve(1, who))
        for call in calls:
            self.assertEqual(self.problems(call, "Chen")[0], ("refused.not_escalated", {"person": "Chen"}))
        self.later(5)
        self.assertIn("escalated", self.reasons("Zhao"))
        self.assertEqual(self.reasons("Chen"), [])
        self.assertFalse(self.incidents.escalated(1))
        self.assertEqual(self.problems(calls[0], "Chen")[0][0], "refused.not_escalated")
        self.later(5)
        self.assertEqual(self.reasons("Chen"), ["escalated_duty"])
        self.assertIn("incident 1 was escalated to you", self.run_aco("messages", "--by", "Chen", "--lang", "en")[1])
        for call in calls:
            call("Chen")
        self.assertEqual(self.simulation.go_on(person="Chen")["state"], "finished")
        self.assertEqual((self.incidents.show(1)["taken_by"], self.actions.show(1)["approvals"], self.actions.show(1)["state"]),
                         ("Chen", ["Chen"], "verified"))
        # What was not escalated stays with the others, and an admin was told of nothing.
        self.assertEqual(self.problems(self.simulation.run, "quiet-night", person="Chen")[0][0], "refused.role")
        self.assertEqual(self.problems(self.incidents.announce, [HOST], 0, 5, "x", "Chen")[0][0], "refused.role")
        self.assertEqual(self.reasons("Li"), [])

    def test_incident_somebody_took(self):
        self.start()
        self.incidents.take(1, "Zhao")
        self.later(60)
        self.assertEqual((self.reasons("Chen"), self.incidents.escalated(1)), ([], False))
        self.assertEqual(self.problems(self.incidents.close, 1, "Chen")[0][0], "refused.not_escalated")

    def test_nobody_is_supervisor(self):
        self.start()
        for name in ("Zhao", "Sun"):
            self.graph_area.people.set_role(name, "engineer", "Li")
        self.later(5)
        self.assertEqual((self.reasons("Chen"), self.incidents.escalated(1)), (["escalated_duty"], True))

    def test_work_order(self):
        """Overdue: the supervisors are told; by the same time again: the duty manager, who may then do all of it."""
        self.start("load-peak")
        self.incidents.take(1, "Zhao")
        order, = self.actions.work_orders()
        self.assertEqual([self.reasons(name).count("order") for name in ("Qian", "Zhao", "Sun", "Chen", "Li")], [1, 0, 0, 0, 0])
        self.assertEqual(self.problems(self.actions.finish_order, order["number"], "done", "Chen")[0][0], "refused.not_escalated")
        minutes = (times.parse(order["due"]) - times.parse(order["created"])).total_seconds() / 60
        self.later(minutes + 1)
        self.assertEqual([self.reasons(name).count("order") for name in ("Qian", "Zhao", "Sun", "Chen", "Li")], [1, 1, 1, 0, 0])
        self.assertFalse(self.actions.work_order(order["number"])["escalated"])
        self.later(minutes)
        self.later(1)
        self.assertEqual([self.reasons(name).count("order") for name in ("Qian", "Zhao", "Sun", "Chen", "Li")], [1, 1, 1, 1, 0])
        self.assertTrue(self.actions.work_order(order["number"])["escalated"] and self.incidents.escalated(1))
        self.assertEqual([(item["to"], item["order"]) for item in self.incidents.show(1)["events"] if item["kind"] == "escalated"],
                         [("duty-manager", order["number"])])
        self.actions.finish_order(order["number"], "done", "Chen")
        self.assertEqual(self.actions.work_order(order["number"])["closed_by"], "Chen")
        self.incidents.close(1, "Chen")


class Again(Recovery):
    def test_fault_returns_after_the_action(self):
        content = json.loads((self.catalogue / "scenarios/configuration-fault.json").read_text(encoding="utf-8"))
        fault = content["faults"][0]
        leak = json.loads((self.catalogue / "faults/connection-leak.json").read_text(encoding="utf-8"))
        write_json(self.catalogue / "faults/leak-again.json", {**leak, "ended_by": []})
        self.change_file("priorities", lambda content: content.update(again_minutes=60))
        self.again()
        self.start(self.scenario(faults=[fault, {**fault, "fault": "leak-again", "at_minute": 30}], minutes=45))
        self.actions.approve(1, "Zhao")
        self.assertEqual(self.simulation.go_on()["state"], "finished")
        shown = self.incidents.show(1)
        self.assertEqual((shown["again"], shown["state"], len(self.incidents.list(1))), (1, "open", 1))
        self.assertEqual([item["runbook"] for item in self.actions.list()], ["undo-configuration"])  # not tried again
        self.assertIn("work_order.again", self.reasons())

    def test_review_of_a_reopened_incident(self):
        self.approved()
        self.reviews.update()
        self.assertEqual(len(self.reviews.list()), 1)
        with self.incidents.store.change():
            self.incidents._open_again(1, self.signals.run(1)["now"])
        self.assertEqual(self.reviews.list(), [])  # listed only while it is closed
        self.incidents.close(1, "Zhao")
        kinds = [item["kind"] for item in self.reviews.show(1)["timeline"]]
        self.assertEqual((kinds.count("closed"), kinds.count("again")), (2, 1))


class Reports(Recovery):
    def test_known_problem(self):
        self.start()
        self.assertEqual(self.actions.report(EAST, "屏幕很慢", "Zhao"), {"incident": 1, "work_order": None})
        entry = self.incidents.show(1)["events"][-1]
        self.assertEqual((entry["kind"], entry["person"], entry["service"], entry["text"]),
                         ("reported", "Zhao", EAST, "屏幕很慢"))

    def test_unknown_problem(self):
        self.start()
        affected = {item["service"] for item in self.incidents.show(1)["services"]}
        other = next(item for item in self.signals.resources if item.startswith("apt:service:") and item not in affected)
        found = self.actions.report(other, "无法使用", "Zhao")
        order = self.actions.work_order(found["work_order"])
        self.assertEqual((found["incident"], order["incident"], order["reason"][0]), (None, None, "work_order.reported"))
        self.actions.finish_order(order["number"], "已修复", "Zhao")
        self.assertEqual(self.refused(self.actions.report, DATABASE, "x", "Zhao"), "refused.no_service")
        self.assertEqual(self.refused(self.actions.report, EAST, " ", "Zhao"), "refused.no_note")
