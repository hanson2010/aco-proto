"""Power, airfield lighting, boarding bridges and fire alarms: ACO finds and explains, people act."""
import datetime

from aco.actions import inspections
from aco.pkg import times

from .support import Airport, slow
from .test_actions import DATABASE, Recovery

SUPPLY, UPS, BRIDGE = "mec:power-supply:supply-1", "mec:ups:it-a", "mec:boarding-bridge:e01"
CIRCUIT, APPROACH = "mec:light-circuit:runway-edge", "mec:light-circuit:approach-09"
ROOM_A, ROOM_B = "apt:room:server-room-a", "apt:room:server-room-b"  # DATABASE is in the second one
PANEL_A, PANEL_B = "mec:fire-panel:server-room-a", "mec:fire-panel:server-room-b"
CONVEYOR = "mec:conveyor:cv-t3-001"


class Scenarios(Airport):
    def setUp(self):
        super().setUp()
        self.open()
        self.act()
        self.collection.load("Li")

    def orders(self):
        return {one["reason"][0]: item for item in self.actions.work_orders() for one in item["changes"]}

    def told(self, name):
        return {item["reason"].split(":")[0] for item in self.graph_area.people.sent(run=1) if item["person"] == name}

    @slow
    def test_voltage_dip(self):
        self.graph_area.people.choose("Wang", priorities=["P0"], services=["apt:service:airport-website"])
        shown = self.run_scenario("voltage-dip")
        self.assertTrue(self.result["score"]["right"], self.result)
        self.assertEqual({item["resource"].split(":")[1] for item in shown["affected"]},
                         {"power-supply", "conveyor", "chiller", "ups"})
        reserve, = shown["reserve"]
        self.assertEqual((reserve["resource"], 0 < reserve["minutes"] < 10), (UPS, True))
        self.assertIn("it:gateway:flight-info", reserve["behind"])
        self.assertNotIn("it:gateway:flight-info", [item["resource"] for item in shown["affected"]])  # not failed
        self.assertIn("On reserve power", self.run_aco("incident", "1")[1])
        # People get the order in which to check, only for what is abnormal.
        self.assertEqual(self.simulation.store.rows("SELECT * FROM simulation_operation"), [])
        steps = [step["en"].split(":")[0] for step in self.orders()["work_order.advice"]["steps"]]
        self.assertEqual([step.split()[0] for step in steps], ["Confirm", "Check", "Restart", "Check"])
        self.assertEqual(self.actions.show(1)["state"], "advised")
        # The safety limit of the reserve: a decision of people, and all admins hear of it.
        order = self.orders()["work_order.unsafe_advice"]
        self.assertEqual((order["resource"], order["quiet"]), (UPS, None))
        self.assertIn("start the generator", self.run_aco("work-order", str(order["number"]))[1])
        self.assertIn("启动发电机", self.run_aco("work-order", str(order["number"]), "--lang", "zh-CN")[1])
        self.assertIn("higher", self.told("Wang"))

    @slow
    def test_one_conveyor_stops(self):
        fault = {"fault": "conveyor-stops", "target": CONVEYOR, "at_minute": 5, "minutes": None}
        shown = self.run_scenario(self.scenario("voltage-dip", minutes=20, faults=[fault]))
        self.assertEqual(shown["candidates"][0]["resource"], CONVEYOR)
        self.assertNotIn(SUPPLY, [item["resource"] for item in shown["candidates"]])
        self.assertEqual(shown["reserve"], [])

    def test_boarding_bridge(self):
        shown = self.run_scenario("bridge-interlock")
        self.assertTrue(self.result["score"]["right"], self.result)
        self.assertIn("Stop the use", self.orders()["work_order.advice"]["steps"][0]["en"])
        self.assertTrue(self.incidents.flights(1)["flights"])
        for language, text in (("en", "Assign another gate"), ("zh-CN", "另行分配登机口")):
            self.assertIn(text, self.run_aco("incident", "1", "--view", "business", "--lang", language)[1])
        for call in ((self.actions.approve, 1, "Zhao"), (self.actions.request, 1, "secure-bridge", "Zhao")):
            self.assertEqual(self.problems(*call), [("refused.only_people", {"id": BRIDGE})])
        self.assertEqual([item["kind"] for item in self.incidents.show(1)["events"]].count("refused"), 1)
        self.assertEqual(shown["nearby"], [])

    def test_overloaded_circuit(self):
        self.run_scenario("circuit-overload")
        self.assertTrue(self.result["score"]["right"], self.result)
        order = self.orders()["work_order.advice"]
        self.assertEqual(order["resource"], "mec:circuit:pier-east")
        self.assertIn("switch off what can wait", order["steps"][0]["en"])
        loads = {item["resource"]: item for item in self.incidents.supplies.show(1)}
        self.assertEqual(len(loads), 10)
        self.assertEqual([name for name, item in loads.items() if item["present"] > 100], ["mec:circuit:pier-east"])
        self.assertTrue(all(item["highest"] is None and not item["advice"] for item in loads.values()))  # no forecast without chillers
        self.assertIn("ACO can only calculate one for circuits that supply chillers", self.run_aco("supplies")[1])

    def test_hot_server_room(self):
        self.run_scenario("server-room-heat")
        self.assertTrue(self.result["score"]["right"], self.result)
        shown, orders = self.incidents.show(1), self.orders()
        self.assertEqual((shown["cause_kind"], shown["priority"]), ("reported", "P0"))
        self.assertLess(shown["opened"], shown["alerts"][-1]["started"])  # found at 27 °C, long before the safety limit
        self.assertEqual(set(orders), {"work_order.advice", "work_order.report_advice"})
        self.assertIn("cooling units", orders["work_order.advice"]["steps"][1]["en"])

    def test_camera_offline(self):
        self.run_scenario("camera-offline")
        self.assertTrue(self.result["score"]["right"], self.result)
        shown = self.incidents.show(1)
        self.assertEqual({item["id"]: self.incidents.state(1, item["id"]) for item in self.graph_area.find(kind="camera")},
                         {item["id"]: "abnormal" if item["id"].endswith("fence-north") else "normal" for item in self.graph_area.find(kind="camera")})
        self.assertEqual({(item["resource"], item["metric"]) for item in shown["alerts"]},
                         {("it:camera:fence-north", "offline"), ("it:camera:fence-north", "frame_rate")})
        self.assertIn("neighboring camera or a patrol", self.orders()["work_order.advice"]["steps"][0]["en"])
        self.assertEqual([(item["service"], item["state"]) for item in shown["services"]], [("apt:service:perimeter-protection", "at_risk")])
        self.assertEqual((shown["priority"], len(self.actions.work_orders(incident=1))), ("P1", 1))

    def camera(self):
        """The advice for a camera, whose work order then also asks for the check of the cause."""
        self.simulation.run("camera-offline", person="Zhao", ask=True)
        before, = self.actions.work_orders(incident=1)
        self.assertEqual(self.actions.check_cause(1, "Zhao"), before["number"])
        order, = self.actions.work_orders(incident=1)
        self.assertEqual((order["reason"][0], order["steps"]), ("work_order.check_cause", before["steps"]))
        self.assertLess(order["due"], before["due"])
        self.simulation.go_on()
        return before

    def test_check_in_the_open_order(self):
        before = self.camera()
        self.assertEqual(self.actions.finish_order(1, "no power", "Zhao", cause="right", keep_open=True), "open")
        order, = self.actions.work_orders(incident=1)
        self.assertEqual((order["state"], order["reason"], order["due"], order["check"]["result"]), ("open", before["reason"], before["due"], "right"))
        self.assertEqual([item["reason"][0] for item in order["changes"]], ["work_order.advice", "work_order.check_cause", "work_order.check_done"])
        self.assertTrue(self.incidents.show(1)["confirmed"])
        self.simulation.go_on()
        self.assertEqual(len(self.actions.work_orders(incident=1)), 1)
        self.assertEqual(self.actions.finish_order(1, "repaired", "Zhao"), "closed")

    def test_check_and_work_done_at_once(self):
        self.camera()
        self.assertEqual(self.actions.finish_order(1, "replaced", "Zhao", cause="right"), "closed")
        self.assertEqual([item["state"] for item in self.actions.work_orders(incident=1)], ["closed"])

    def test_check_rules_the_cause_out(self):
        self.camera()
        self.assertEqual(self.problems(self.actions.finish_order, 1, "it works", "Zhao", cause="unknown", keep_open=True)[0][0], "refused.no_work_left")
        self.assertEqual(self.actions.finish_order(1, "it works", "Zhao", cause="unknown"), "closed")

    def test_hot_battery_and_fire_alarm(self):
        self.run_scenario("ups-battery-hot")
        self.assertTrue(self.result["score"]["right"], self.result)
        battery, fire = (self.incidents.show(number) for number in (1, 2))
        self.assertLess(battery["opened"], fire["opened"])
        self.assertEqual((battery["cause"], battery["priority"]), (UPS, "P0"))
        self.assertEqual((fire["cause"], fire["cause_kind"], fire["priority"]), (PANEL_A, "alarm", "P0"))
        self.assertEqual([(item["resource"], item["metric"], item["incident"]) for item in fire["nearby"]],
                         [(UPS, "battery_temperature", 1)])
        shown = self.run_aco("incident", "2")[1]
        self.assertIn("not proven", shown)
        self.assertIn("Alarm reported by: Fire alarm panel", shown)  # it reports itself: nobody is asked for a cause
        self.assertNotIn("has to confirm", shown)
        heat, alarm = self.actions.work_orders()  # one for the battery, which became urgent, and one for the fire alarm
        self.assertEqual([item["reason"][0] for item in heat["changes"]], ["work_order.unknown_cause", "work_order.unsafe_advice"])
        self.assertEqual((heat["reason"][0], heat["urgent"], alarm["reason"][0]), ("work_order.unsafe_advice", True, "work_order.alarm"))
        self.assertIn("Follow the fire plan", self.run_aco("work-order", "2")[1])
        self.assertEqual([item["area"] for item in self.actions.alarms(1) if item["blocked"]], [ROOM_A])

    @slow
    def test_lighting(self):
        shown = self.run_scenario("lighting-insulation")
        self.assertTrue(self.result["score"]["right"], self.result)
        unsafe, = self.actions.work_orders()  # one for the circuit, which became urgent and then needs no quiet time
        self.assertEqual((unsafe["reason"][0], unsafe["resource"], unsafe["quiet"], bool(unsafe["steps"])), ("work_order.unsafe_advice", CIRCUIT, None, True))
        self.assertEqual(shown["priority"], "P0")
        # While the insulation falls, the work order shows the time that is left and one without flights.
        self.run_scenario(self.scenario("lighting-insulation", minutes=4 * 1440))
        order, = self.actions.work_orders(run=2)
        self.assertEqual(order["reason"][0], "work_order.advice")
        since, until = (int(times.parse(order["quiet"][name]).timestamp()) for name in ("at", "until"))
        self.assertGreaterEqual(until - since, 20 * 60)
        hits = {CIRCUIT, "apt:service:runway-operation"}
        # free as far as the flights were known when the advice was given; a delay announced later can move one in
        given = int(times.parse(order["changes"][-1]["at"]).timestamp())
        moved = {row["number"] for row in self.signals.store.rows(
            "SELECT number FROM signals_flight_change WHERE run = 2 AND field = 'expected' AND at > ?", given)}
        self.assertEqual([item for item in self.signals.flights.used(2, hits, since + 900, until - 900) if item[2]["number"] not in moved], [])
        self.assertEqual(order["left"]["metric"], "insulation")
        self.assertIn("is expected to reach its limit", self.run_aco("work-order", str(order["number"]))[1])
        # Nobody recorded an inspection: one message for each part of a day and kind.
        found = {item["resource"]: item for item in self.actions.inspections(1)}
        self.assertEqual((len(found[APPROACH]["missed"]), len(found[CIRCUIT]["missed"])), (7, 21))
        sent = [item for item in self.graph_area.people.sent(run=1) if item["reason"].startswith("inspection")]
        self.assertEqual({name: sum(item["person"] == name for item in sent) for name in ("Li", "Zhao", "Qian")},
                         {"Li": 0, "Zhao": 28, "Qian": 28})
        self.assertIn("Missed inspection", self.run_aco("messages", "--by", "Zhao")[1])


class Inspections(Airport):
    def test_parts_of_the_day(self):
        zone = datetime.timezone(datetime.timedelta(hours=8))
        midnight = int(times.parse("2026-12-12T00:00:00+08:00").timestamp())
        hour = 3600

        def state(now, *done, started=midnight + 9 * hour):
            found = inspections.state(3, started, now, zone, done)
            return found["state"], found["since"], len(found["missed"])
        first = midnight + 16 * hour  # the first full part after the start
        self.assertEqual(state(midnight + 10 * hour), ("later", first, 0))
        self.assertEqual(state(first), ("due", first, 0))
        self.assertEqual(state(first + hour, first), ("done", first, 0))
        self.assertEqual(state(first + 8 * hour, first), ("due", first + 8 * hour, 0))
        self.assertEqual(state(first + 8 * hour), ("due", first + 8 * hour, 1))
        self.assertEqual(state(midnight, started=midnight)[:2], ("due", midnight))

    def test_recorded(self):
        self.open()
        self.collection.load("Li")
        self.run_scenario(self.scenario("lighting-insulation", minutes=600, faults=[]))
        self.assertIn("Missed: 1", self.run_aco("inspections")[1])
        self.assertEqual(self.run_aco("inspected", CIRCUIT, "--note", "all lamps work", "--by", "Zhao")[0], 0)
        found = {item["resource"]: item for item in self.actions.inspections(1)}
        self.assertEqual((found[CIRCUIT]["state"], found[CIRCUIT]["last"]["person"]), ("done", "Zhao"))
        self.assertEqual(found[APPROACH]["state"], "due")
        for values, key in (((CIRCUIT, " ", "Zhao"), "refused.no_note"), ((UPS, "x", "Zhao"), "refused.no_inspection"),
                            ((CIRCUIT, "x", "Nobody"), "refused.no_role")):
            self.assertEqual(self.problems(self.actions.inspected, *values)[0][0], key)

    def test_wrong_files_are_refused(self):
        for change, item in ((lambda content: content["inspections"][0].update(per_day=7), "per_day"),
                             (lambda content: content["inspections"][0].update(resources=[]), "resources"),
                             (lambda content: content.update(inspections=None), "inspections")):
            path = self.catalogue / "inspections.json"
            original = path.read_bytes()
            self.change_file("inspections", change)
            self.assertEqual(self.problems(self.open)[0][1]["item"], item)
            path.write_bytes(original)


class FireAlarm(Recovery):
    def fire(self, panel=PANEL_B, at_minute=14, minutes=3, **changes):
        """The action for the database waits from minute 12:30."""
        name = self.scenario(**changes)

        def add(content):
            content["senders"].append(panel)
            if at_minute:
                content["faults"].append({"fault": "fire-alarm", "target": panel, "at_minute": at_minute, "minutes": minutes})
        self.change_file(f"scenarios/{name}", add)
        return name

    def test_waiting_action_is_withdrawn(self):
        self.start(self.fire(minutes=2))
        self.assertEqual(self.result["state"], "waiting")
        self.simulation.go_on(minutes=3)
        self.assertEqual(self.kinds()[-1], "withdrawn")
        self.assertEqual(self.actions.show(1)["records"][-1]["reason"][1]["area"]["en"], "Server room B")
        self.assertIn("work_order.fire_alarm", self.reasons(incident=1))
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_withdrawn")
        self.assertEqual(len(self.actions.list()), 1)
        # Alarm, end of the signal, and the word of an admin.
        self.assertIn("fire alarm since", self.run_aco("alarms")[1])
        self.assertEqual(self.refused(self.actions.alarm_over, ROOM_B, "safe", "Zhao"), "refused.alarm_active")
        self.simulation.go_on(minutes=3)
        self.assertEqual((self.actions.alarms(1)[0]["state"], self.actions.alarms(1)[0]["blocked"]), ("normal", True))
        self.assertIn("until a supervisor says", self.run_aco("alarms")[1])
        self.assertEqual(len(self.actions.list()), 1)
        self.assertEqual(self.refused(self.actions.alarm_over, ROOM_B, "safe", "Qian"), "refused.role")
        self.assertEqual(self.refused(self.actions.alarm_over, ROOM_B, "", "Zhao"), "refused.no_note")
        self.assertEqual(self.run_aco("alarm-over", ROOM_B, "--note", "false alarm", "--by", "Zhao")[0], 0)
        self.assertEqual(self.refused(self.actions.alarm_over, ROOM_B, "safe", "Zhao"), "refused.no_alarm")
        self.again()
        self.simulation.go_on(minutes=1)
        self.assertEqual([item["state"] for item in self.actions.list()], ["withdrawn", "rehearsed"])

    def test_no_proposal_during_an_alarm(self):
        self.start(self.fire(at_minute=1, minutes=None))
        self.assertEqual((self.result["state"], self.actions.list()), ("finished", []))
        self.assertIn("work_order.fire_alarm", self.reasons())

    def test_other_areas_go_on(self):
        self.approved(self.fire(PANEL_A))
        self.assertEqual(self.kinds()[-1], "verified")

    def test_action_in_progress_is_not_undone(self):
        self.approved(self.fire(minutes=None, operations=[{"do": "restore_setting", "result": "no_effect"}]))
        self.assertEqual(self.kinds()[-3:], ["carried_out", "check_failed", "not_recovered"])
        self.assertEqual(len(self.simulation.store.rows("SELECT * FROM simulation_operation")), 1)
        order = next(item for item in self.actions.work_orders() if item["reason"][0] == "work_order.fire_not_undone")
        self.assertTrue(order["steps"])

    def test_silent_panel_needs_two_approvals(self):
        self.start(self.fire(at_minute=None, silent=[{"resource": PANEL_B, "at_minute": 1}]))
        self.assertEqual(self.result["state"], "waiting")
        self.assertEqual(self.actions.alarms(1)[0]["state"], "unknown")
        self.assertIn("unknown", self.run_aco("alarms")[1])
        number = self.result["actions"][0]
        shown = self.actions.show(number)
        self.assertEqual((shown["risk"]["level"], shown["approvals_needed"], shown["risk"]["factors"]["fire_unknown"]),
                         ("high", 2, ROOM_B))
        self.assertIn("sends no data, so two people", self.run_aco("action", str(number))[1])
        panel = next(item for item in self.incidents.list(1) if item["cause"] == PANEL_B)
        self.assertEqual({item["person"] for item in self.graph_area.people.sent(incident=panel["number"])} & {"Li", "Sun", "Zhao"},
                         {"Sun", "Zhao"})
        incident = shown["incident"]
        if not self.incidents.show(incident)["confirmed"]:
            self.incidents.confirm_cause(incident, DATABASE, "Zhao")
        self.assertEqual(self.actions.approve(number, "Zhao"), 1)
        self.assertEqual(self.refused(self.actions.approve, number, "Zhao"), "refused.same_admin")
        self.assertEqual(self.actions.approve(number, "Sun"), 0)
        self.simulation.go_on()
        self.assertEqual(self.kinds(number)[-1], "verified")


class Files(Airport):
    def test_wrong_files_are_refused(self):
        for file, change, item in (
                ("metrics/ups", lambda content: content["reserve_left"]["safety_limit"].update(advice=3), "reserve_left.safety_limit"),
                ("metrics/ups", lambda content: content["reserve_left"].update(safety_limit={"advice": "x"}),
                 "reserve_left.safety_limit"),
                ("types/ups", lambda content: content.update(reserve={"active": "on_battery"}), "reserve"),
                ("runbooks/restart-after-dip", lambda content: content["order"][0].update(type="x"), "order"),
                ("runbooks/restart-after-dip", lambda content: content.update(steps=["x"]), "steps"),
                ("runbooks/secure-bridge", lambda content: content.update(airport_advice=1), "airport_advice")):
            path = self.catalogue / f"{file}.json"
            original = path.read_bytes()
            self.change_file(file, change)
            self.assertEqual(self.problems(self.open)[0][1]["item"], item)
            path.write_bytes(original)
