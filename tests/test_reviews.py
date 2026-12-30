from aco.pkg import times

from .support import write_json
from .test_actions import CORE, DATABASE, GATEWAY, LAYOUT, SEARCH, SLOW, Recovery

DISPLAYS = "apt:service:flight-displays-east"
TABLES = {"event": ("signals", "signals_event"), "alert": ("incidents", "incidents_alert"),
          "analysis": ("incidents", "incidents_analysis"), "incident": ("incidents", "incidents_incident"),
          "incident_event": ("incidents", "incidents_event"), "step": ("actions", "actions_step"), "work_order": ("actions", "actions_work_order")}


class Closed(Recovery):
    def closed(self, name="configuration-fault"):
        """A run whose first action is approved. Returns the number of its incident."""
        run = self.start(name)["run"]
        if self.result["state"] == "waiting":
            self.actions.approve(self.actions.waiting(run)[0], "Zhao")
            self.simulation.go_on()
        incident = self.incidents.list(run)[0]["number"]
        if self.incidents.show(incident)["state"] == "open":
            self.incidents.close(incident, "Zhao")
        self.reviews.update()
        return incident


class Facts(Closed):
    def test_configuration_fault(self):
        review = self.reviews.show(self.closed())
        self.assertEqual([(item["kind"], item.get("did"), item["at"][14:19]) for item in review["timeline"]], [
            ("change", None, "08:00"), ("first_alert", None, "10:45"), ("cause", None, "11:30"),
            ("action", "proposed", "12:30"), ("action", "rehearsed", "12:30"), ("action", "approved", "12:30"),
            ("taken", None, "12:30"), ("action", "carried_out", "12:35"), ("action", "verified", "16:35"), ("closed", None, "16:35")])
        self.assertEqual(review["response"], {"start": "2026-12-12T00:10:00Z", "known": True, "detected_s": 45,
                                              "recovered_s": 395})
        self.assertEqual((review["cause"]["resource"], review["cause"]["sure"]), (DATABASE, True))

    def test_every_line_names_its_record(self):
        for name in ("configuration-fault", "load-peak"):
            for item in self.reviews.show(self.closed(name))["timeline"]:
                area, table = TABLES[item["record"]]
                row, = getattr(self, area).store.rows(f"SELECT * FROM {table} WHERE number = ?", item["number"])
                known = {times.text(row[column]) for column in
                         ("at", "raised", "until", "created", "closed_at", "cause_at") if column in row.keys()}
                self.assertIn(item["at"], known, item)

    def test_impact(self):
        impact = self.reviews.show(self.closed())["impact"]
        gateway = next(item for item in impact["resources"] if item["resource"] == GATEWAY)
        displays = next(item for item in impact["services"] if item["resource"] == DISPLAYS)
        self.assertEqual((gateway["seconds"], displays["seconds"], displays["behind"]), (150, 150, [GATEWAY]))
        back = [item for item in self.signals.readings(1, GATEWAY, "response_time", 0, 2**40)
                if item.at == int(times.parse(gateway["until"]).timestamp())]
        self.assertLess(back[0].value, 500)  # the first reading in its range, not the end of the alert

    def test_without_trigger_and_without_action(self):
        review = self.reviews.show(self.closed("load-peak"))
        self.assertEqual((review["trigger"]["state"], review["trigger"]["change"]), ("none", None))
        self.assertIsNone(review["response"]["recovered_s"])
        self.assertIn("work_order", [item["kind"] for item in review["timeline"]])

    def test_incident_without_a_known_fault(self):
        silent = [{"resource": CORE, "at_minute": 10, "minutes": 5}]
        review = self.reviews.show(self.closed(self.scenario(faults=[], changes=[], silent=silent, traces=[])))
        self.assertFalse(review["response"]["known"])
        self.assertEqual(review["response"]["start"], self.incidents.show(1)["first"])
        self.assertIn("unknown. Times count from the first abnormal reading", self.run_aco("review", "1")[1])

    def test_open_incidents_have_no_review(self):
        self.start()
        self.reviews.update()
        self.assertEqual(self.reviews.list(), [])
        self.assertEqual(self.refused(self.reviews.show, 1), "refused.not_closed")
        self.assertEqual(self.refused(self.reviews.show, 9), "refused.unknown_incident")


class Prevention(Closed):
    def unconfirmed(self):
        logs = [{"every_s": 10, "level": "error", "text": "慢"}]
        fault = self.fault(CORE, [{"steps": 1, "types": ["gateway"], "delay_s": 20, **SLOW}], **SLOW, logs=logs)
        return self.scenario(changes=[], faults=[fault, {**fault, "target": SEARCH, "spread": False},
                                                 {**fault, "target": LAYOUT, "spread": False}])

    def kinds(self, incident):
        return [item["kind"] for item in self.reviews.show(incident)["records"]]

    def test_records_fit_the_cause(self):
        first = self.closed()
        self.assertEqual(self.kinds(first), ["inspection", "change_rule", "failure_mode"])
        for item in self.reviews.show(first)["records"]:
            self.assertEqual((item["type"], item["incidents"], item["setting"]), ("database", [first], "idle_timeout"))
        self.assertEqual(self.kinds(self.closed("load-peak")), ["inspection", "capacity", "drill"])
        self.assertIn("load-peak", self.reviews.show(2)["records"][2]["text"]["en"])

    def test_accepted_failure_mode_is_recognised(self):
        before = self.incidents.show(self.closed())
        self.assertEqual(before["failure_modes"], [])
        self.reviews.accept(3, "Zhao")
        again = self.incidents.show(self.closed())
        self.assertEqual([(item["number"], item["incident"]) for item in again["failure_modes"]], [(1, 1)])
        self.assertEqual(again["similar"][0]["recovery"]["action"], 1)
        self.assertEqual([item["points"] for item in again["candidates"]], [item["points"] for item in before["candidates"]])
        record, = (item for item in self.reviews.show(2)["records"] if item["kind"] == "failure_mode")
        self.assertEqual((record["number"], record["incidents"], record["state"]), (3, [1, 2], "accepted"))
        self.assertEqual(self.incidents.show(self.closed("load-peak"))["failure_modes"], [])

    def test_declined_record(self):
        self.closed()
        self.assertEqual(self.refused(self.reviews.decline, 3, "", "Zhao"), "refused.no_reason")
        self.reviews.decline(3, "重复", "Zhao")
        record = self.reviews.store.record(3)
        self.assertEqual((record["state"], record["reason"], record["person"]), ("declined", "重复", "Zhao"))
        for call in (lambda: self.reviews.accept(3, "Zhao"), lambda: self.reviews.decline(3, "x", "Zhao")):
            self.assertEqual(self.refused(call), "refused.record_declined")
        second = self.closed()
        self.assertEqual(self.incidents.show(second)["failure_modes"], [])
        self.assertEqual([item["declined_before"] for item in self.reviews.show(second)["records"]], [None, None, 3])
        self.assertEqual(self.refused(self.reviews.accept, 9, "Zhao"), "refused.unknown_record")

    def test_unconfirmed_cause(self):
        review = self.reviews.show(self.closed(self.unconfirmed()))
        self.assertFalse(review["cause"]["sure"])
        record, = (item for item in review["records"] if item["kind"] == "failure_mode")
        self.assertEqual(self.refused(self.reviews.accept, record["number"], "Zhao"), "refused.record_unconfirmed")
        self.assertIn("Unconfirmed cause", self.run_aco("review", "1")[1])

    def test_rules_are_checked(self):
        for content, item in (({}, "rules"), ([{"when": {}}], "propose"), ([{"when": {"kinds": ["x"]}, "propose": []}], "when.kinds"),
                              ([{"when": {}, "propose": [{"kind": "x", "text": "y"}]}], "propose")):
            write_json(self.catalogue / "prevention.json", content)
            code, _, error = self.run_aco("reviews")
            self.assertEqual(code, 1)
            self.assertIn(f"prevention.json: {item}", error)


class FollowUps(Closed):
    def test_owner_due_date_and_end(self):
        self.closed()
        self.assertEqual([item["incident"] for item in self.reviews.list()], [1])
        self.reviews.accept(1, "Zhao")
        self.reviews.accept(2, "Zhao", owner="Sun", due="2020-01-31")
        self.reviews.decline(3, "x", "Zhao")
        self.reviews.change_follow_up(1, "Qian", owner="Zhao")
        self.assertEqual([(item["owner"], item["due"], item["overdue"]) for item in self.reviews.follow_ups()],
                         [("Zhao", None, False), ("Sun", "2020-01-31", True)])
        self.reviews.change_follow_up(2, "Sun", done=True)
        self.assertEqual([(item["state"], item["overdue"]) for item in self.reviews.follow_ups()],
                         [("open", False), ("done", False)])

    def test_what_waits_for_people(self):
        self.closed()
        self.assertEqual(self.reviews.waits(1), {"lessons": 1, "work": 2, "no_owner": 0})
        self.assertIsNone(self.reviews.accept(3, "Zhao"))  # a reference case is no work
        self.reviews.accept(1, "Zhao")
        self.reviews.decline(2, "x", "Zhao")
        self.assertEqual(self.reviews.waits(1), {"lessons": 0, "work": 0, "no_owner": 1})
        self.reviews.change_follow_up(1, "Zhao", owner="Qian")
        self.assertEqual(self.reviews.waits(1)["no_owner"], 0)

    def test_refusals(self):
        self.closed()
        self.assertEqual(self.refused(lambda: self.reviews.accept(1, "Zhao", due="soon")), "refused.bad_date")
        self.reviews.accept(1, "Zhao")
        self.assertEqual(self.refused(self.reviews.accept, 1, "Zhao"), "refused.record_accepted")
        change = self.reviews.change_follow_up
        self.assertEqual(self.refused(change, 1, "Qian"), "refused.nothing_to_change")
        self.assertEqual(self.refused(change, 9, "Qian"), "refused.unknown_follow_up")
        change(1, "Qian", done=True)
        self.assertEqual(self.reviews.follow_ups()[0]["owner"], "Qian")
        self.assertEqual(self.refused(lambda: change(1, "Qian", owner="Sun")), "refused.follow_up_done")


class Export(Closed):
    def test_export(self):
        self.closed()
        file = self.folder / "review.md"
        self.assertEqual(self.run_aco("review", "1", "--export", str(file), "--lang", "zh-CN")[0], 0)
        text = file.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# 第 1 次运行事件 1 的复盘"))
        for part in ("## 时间线", "## 影响", "## 典型案例", "## 提议的后续工作（在“主管”页决定）", "- 08:16:35"):
            self.assertIn(part, text)
        file.write_text("mine", encoding="utf-8")
        code, _, error = self.run_aco("review", "1", "--export", str(file))
        self.assertEqual((code, file.read_text(encoding="utf-8")), (1, "mine"))
        self.assertIn("already exists", error)
        self.assertIn("cannot be written", self.run_aco("review", "1", "--export", str(self.folder / "none/x.md"))[2])
