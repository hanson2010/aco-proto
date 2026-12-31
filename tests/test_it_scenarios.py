import json

from aco.simulation.plant import Effect, Plant

from .support import Airport, relation, write_json, slow
from .test_actions import DATABASE, Recovery

MESSAGES, SWITCH, STANDBY = "it:message-service:airport", "it:switch:dist-east", "it:network-link:east-standby"
EAST = [f"it:display:east-{number:02}" for number in range(1, 13)]
POINTS = [f"it:access-point:east-{number:02}" for number in range(1, 9)]
ACCESS = [f"it:switch:access-east-{number}" for number in range(1, 5)]
DISPLAYS = "apt:service:flight-displays-east"


class Rise(Airport):
    rise = {"per_s": 2, "clears_s": 10}

    def levels(self, effect, *times):
        return [round(effect.risen(at, self.rise), 6) for at in times]

    def test_rise_and_return(self):
        effect = Effect("x", 100, 200, 1, {})
        self.assertEqual(self.levels(effect, 0, 100, 110, 200, 205, 210, 300), [0, 0, 20, 200, 100, 0, 0])

    def test_ended_and_brought_back(self):
        effect = Effect("x", 100, 1000, 1, {}, switches=((150, False), (155, True)))
        self.assertEqual(self.levels(effect, 150, 155, 160), [100, 50, 60])

    def test_ended_before_it_began(self):
        effect = Effect("x", 100, 1000, 1, {}, switches=((50, False),))
        self.assertEqual(self.levels(effect, 150, 500), [0, 0])

    def test_faulty_files(self):
        self.open()
        self.change_file("scenarios/stalled-feed", lambda content: content.update(flight_updates="some"))
        self.assertEqual(self.problems(self.simulation.run, "stalled-feed")[0][1]["item"], "flight_updates")
        self.change_file("scenarios/stalled-feed", lambda content: content.pop("flight_updates"))
        for effect in ({"rise": 1}, {"rise": {"per_s": 1}}, {"rise": {"per_s": 1, "clears_s": 0}}):
            self.change_file("faults/feed-stalled",
                             lambda content: content["target"]["metrics"].update(data_age=effect))
            self.assertEqual(self.problems(self.simulation.run, "stalled-feed")[0][1],
                             {"file": "feed-stalled.json", "item": "data_age"})
        self.change_file("faults/switch-failed", lambda content: content["target"].update(silent="yes"))
        self.assertEqual(self.problems(self.simulation.run, "pier-network")[0][1]["item"], "silent")
        self.close_all()
        self.change_file("usual", lambda content: content["display"]["metrics"]["data_age"].update(needs_updates="x"))
        with self.assertRaises(Exception) as caught:
            self.open()
        self.assertEqual(caught.exception.problems[0][1]["item"], "display.needs_updates")


class Standby(Recovery):
    def status(self, *found):
        """Loads other standbys of the switch: pairs of name and status."""
        content = json.loads((self.catalogue / "airport/network.json").read_text(encoding="utf-8"))
        mine = {STANDBY, "it:network-link:one", "it:network-link:two"}
        content["relations"] = [item for item in content["relations"]
                                if not mine & {item["source"], item["target"]}]
        model = next(item for item in content["resources"] if item["id"] == "it:network-link:west-standby")
        content["resources"] = [item for item in content["resources"] if item["id"] not in mine]
        for name, status in found:
            content["resources"].append({**model, "id": f"it:network-link:{name}", "status": status})
            content["relations"].append(relation(f"it:network-link:{name}", "STANDBY_FOR", SWITCH))
        write_json(self.catalogue / "airport/network.json", content)
        self.graph_area.load(self.catalogue / "airport", "airport", "Li")
        self.again()

    def test_it_carries_no_failure(self):
        self.assertEqual(self.graph_area.standbys(SWITCH), {STANDBY: "standby"})
        self.assertEqual(self.graph_area.standbys(DATABASE), {})
        for found in (self.graph_area.impact(STANDBY), self.graph_area.causes(SWITCH)):
            self.assertNotIn(STANDBY, [item["id"] for item in found["resources"]])
            self.assertNotIn(SWITCH, [item["id"] for item in found["resources"]])

    def test_exactly_one_that_is_ready(self):
        for found, runbook in (([("one", "standby")], "use-standby"), ([("one", "in_service")], None),
                               ([("one", "standby"), ("two", "standby")], None),
                               ([("one", "standby"), ("two", "in_service")], "use-standby")):
            self.status(*found)
            run = self.start("pier-network")["run"]
            self.assertEqual([item["runbook"] for item in self.actions.list(run=run)], [runbook] if runbook else [])
            self.assertEqual(self.reasons(run=run), [] if runbook else ["work_order.no_runbook"])

    def test_airport_loaded_before_standbys_were_known(self):
        self.status()
        self.assertEqual(self.refused(self.simulation.run, "pier-network"), "refused.no_standby")
        self.assertEqual(self.simulation.runs(), [])
        self.assertIn("aco load catalogue/airport", self.run_aco("run", "pier-network")[2])

    def test_undo_brings_the_silence_back(self):
        files = self.simulation.files
        plant = Plant(files, files.scenario("pier-network"), 1, self.graph_area.paths())
        self.assertTrue(plant._silent(EAST[0], 700))
        plant.operate("use_standby", SWITCH, plant.start + 750)
        self.assertEqual([plant._silent(EAST[0], at) for at in (745, 750)], [True, False])
        plant.operate("use_main", SWITCH, plant.start + 800)
        self.assertTrue(plant._silent(EAST[0], 800))

    def test_runbook_file(self):
        self.change_file("runbooks/use-standby", lambda content: content.update(undo=None, repair=[]))
        self.assertEqual({values["item"] for _, values in self.problems(
            type(self.actions), self.database, self.catalogue, self.graph_area, self.signals, self.incidents)},
            {"undo", "repair"})


class StalledFeed(Recovery):
    def test_from_detection_to_recovery(self):
        self.assertEqual(self.start("stalled-feed")["state"], "waiting")
        found = self.incidents.show(1)
        self.assertEqual((found["result"], found["confidence"], found["cause"], found["priority"]),
                         ("to_confirm", 0.8, MESSAGES, "P0"))
        self.assertEqual(sum(item["resource"].startswith("it:display:") for item in found["affected"]), 40)
        self.assertEqual({item["metric"] for item in found["alerts"]}, {"data_age", "waiting_updates"})
        for name in ("response_time", "error_share"):  # everything else looks healthy
            self.assertLess(max(item.value for item in self.signals.readings(
                1, "it:gateway:flight-info", name, self.signals.run(1)["started"], 2**40)), 300)
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_cause")
        self.incidents.confirm_cause(1, MESSAGES, "Zhao")
        shown = self.actions.show(1)
        self.assertEqual((shown["tier"], shown["risk"]["level"], shown["risk"]["raised"], shown["approvals_needed"]),
                         ("T2", "high", True, 2))
        self.assertEqual([self.actions.approve(1, name) for name in ("Zhao", "Sun")], [1, 0])
        self.assertEqual(self.simulation.go_on()["state"], "finished")
        self.assertEqual((self.actions.show(1)["state"], self.incidents.show(1)["state"]), ("verified", "closed"))
        now = self.signals.run(1)["now"]
        for resource_id, metric in ((MESSAGES, "data_age"), (MESSAGES, "waiting_updates"), (EAST[0], "data_age")):
            self.assertLess(max(item.value for item in self.signals.readings(1, resource_id, metric, now - 300, now)), 30)
        east = next(item for item in self.incidents.services(1) if item["service"] == DISPLAYS)
        self.assertEqual((east["used"], east["unknown"]), (3, 0))

    def test_updates_that_still_wait(self):
        """The displays are current again, but the waiting updates take longer than the check."""
        self.change_file("faults/feed-stalled", lambda content: content["target"]["metrics"]["waiting_updates"].update(
            rise={"per_s": 10, "clears_s": 600}))
        self.start("stalled-feed")
        self.assertEqual(self.actions.show(1)["state"], "rehearsal_failed")
        self.assertEqual(self.reasons(), ["work_order.rehearsal_failed"])

    def test_low_flight_load_needs_one_approval(self):
        self.start(self.scenario("stalled-feed", flight_load=[{"from_minute": 0, "load": "low"}]))
        self.incidents.confirm_cause(1, MESSAGES, "Zhao")
        self.assertEqual((self.actions.show(1)["risk"]["level"], self.actions.approve(1, "Zhao")), ("medium", 0))

    def test_nobody_decides(self):
        self.start("stalled-feed")
        while self.simulation.runs()[-1]["state"] == "waiting":
            self.simulation.go_on()
        self.assertTrue(self.simulation.runs()[-1]["right"])
        self.assertEqual((self.incidents.show(1)["state"], self.reasons()), ("open", ["work_order.undecided"]))
        self.assertEqual(self.incidents.noise(1)["escalations"], 3)  # both supervisors, then the duty manager
        self.assertEqual(next(item for item in self.incidents.services(1) if item["service"] == DISPLAYS)["used"], 14)

    def test_quiet_night(self):
        self.assertEqual(self.start("quiet-night")["state"], "finished")
        self.assertEqual((self.incidents.list(1), self.incidents.noise(1)["received"]), ([], 0))
        self.assertTrue(self.simulation.runs()[0]["right"])
        self.assertEqual({item.value for item in self.signals.readings(1, EAST[0], "data_age", 0, 2**40)}, {0})

    def test_long_lists_are_shortened(self):
        self.start("stalled-feed")
        for language, more in (("en", "and 37 more"), ("zh-CN", "另有 37 个")):
            output = self.run_aco("incident", "1", "--lang", language)[1]
            self.assertEqual(output.count(more), 4, output)  # paths, alerts and what two candidates do not explain
            self.assertLess(len(output.splitlines()), 65)
        found = json.loads(self.run_aco("incident", "1", "--json")[1])
        self.assertEqual((len(found["alerts"]), len(found["affected"])), (42, 41))


class PierNetwork(Recovery):
    def test_from_detection_to_recovery(self):
        self.assertEqual(self.start("pier-network")["state"], "waiting")
        found = self.incidents.show(1)
        self.assertEqual((found["result"], found["cause"], found["cause_kind"], found["priority"], len(found["alerts"])),
                         ("to_confirm", SWITCH, "silent", "P1", 1))
        self.assertEqual({item["resource"]: item["state"] for item in found["affected"]},
                         dict.fromkeys([SWITCH, *ACCESS, *EAST, *POINTS], "unknown"))
        began = self.signals.run(1)["started"] + 600
        self.assertEqual(self.signals.readings(1, EAST[0], "data_age", began, 2**40), [])
        self.assertEqual(self.signals.events(1, "log", SWITCH, began, 2**40).items, [])
        self.incidents.confirm_cause(1, SWITCH, "Zhao")
        shown = self.actions.show(1)
        self.assertEqual((shown["tier"], shown["risk"]["level"], shown["standby"]), ("T2", "medium", STANDBY))
        self.assertEqual(self.actions.approve(1, "Zhao"), 0)
        self.simulation.go_on()
        self.assertEqual(self.actions.show(1)["state"], "verified")
        now = self.signals.run(1)["now"]
        for item in (*EAST, *POINTS):
            self.assertEqual(self.incidents.state(1, item), "normal")
            for name in self.signals.known[item]:
                self.assertGreater(len(self.signals.readings(1, item, name, now - 120, now)), 7)
        self.assertEqual(self.reasons(), ["work_order.repair"])  # the switch itself is still broken
        self.assertEqual(len(self.actions.work_orders()[0]["steps"]), 2)
        self.assertEqual(next(item for item in self.incidents.services(1) if item["service"] == DISPLAYS)["unknown"], 1)
        self.reviews.update()
        proposals = [item["kind"] for item in self.reviews.show(1)["records"]]
        self.assertEqual(proposals, ["inspection", "failure_mode", "drill"])

    def test_one_device_stays_silent(self):
        """The action is not verified, so it is undone."""
        self.start(self.scenario("pier-network", silent=[{"resource": EAST[4], "at_minute": 13}]))
        self.incidents.confirm_cause(1, SWITCH, "Zhao")
        self.actions.approve(1, "Zhao")
        self.simulation.go_on()
        self.assertEqual((self.actions.show(1)["state"], self.reasons()), ("undone", ["work_order.undone"]))

    def test_standby_fails_too(self):
        self.assertEqual(self.start("pier-network-no-standby")["state"], "finished")
        self.assertEqual(self.actions.show(1)["state"], "rehearsal_failed")
        order, = self.actions.work_orders()
        self.assertEqual((order["reason"][0], order["resource"], len(order["steps"])),
                         ("work_order.rehearsal_failed", SWITCH, 2))
        self.assertIn("on site", order["steps"][0]["en"])
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_rehearsal_failed")
        east = next(item for item in self.incidents.services(1) if item["service"] == DISPLAYS)
        self.assertEqual((east["unknown"], east["used"], east["measured"]), (14, 0, 10))

    def test_stopped_run_gives_the_same_result(self):
        self.start("stalled-feed")
        for _ in range(3):
            self.again()
            self.simulation.go_on(minutes=1)
        self.start("stalled-feed")
        self.simulation.go_on(minutes=3)
        self.assertEqual(*[[(item.at, item.value) for item in self.signals.readings(
            run, MESSAGES, "waiting_updates", 0, 2**40)] for run in (1, 2)])


class WifiLogin(Recovery):
    LOGIN = "it:application:wifi-login"

    def test_nobody_has_to_decide(self):
        self.assertEqual(self.start("wifi-login-hangs", ask=True)["state"], "finished")
        found, action = self.incidents.show(1), self.actions.show(1)
        self.assertEqual((found["cause"], found["confidence"], found["result"], found["state"]), (self.LOGIN, 1.0, "likely", "closed"))
        self.assertEqual((action["runbook"], action["tier"], action["risk"]["level"], action["state"], action["approvals"]),
                         ("restart-application", "T1", "low", "verified", []))

    def test_only_advice_without_act_mode(self):
        self.actions.set_mode("advice", "Li")
        self.start("wifi-login-hangs")
        self.assertEqual(self.simulation.store.rows("SELECT * FROM simulation_operation"), [])
        self.assertEqual(len(self.actions.work_orders()), 1)

    def test_more_important_applications_are_left_to_people(self):
        self.start(self.hung())
        self.assertEqual((self.incidents.show(1)["result"], self.actions.list()), ("likely", []))
        self.assertEqual(len(self.actions.work_orders()), 1)


class SameSettings(Recovery):
    @slow
    def test_all_scenarios_with_other_seeds(self):
        for seed in (1, 7):
            for name in ("configuration-fault", "load-peak", "stalled-feed", "pier-network", "pier-network-no-standby",
                         "quiet-night", "wifi-login-hangs"):
                run = self.start(name, seed=seed)["run"]
                while self.simulation.runs()[-1]["state"] == "waiting":
                    self.simulation.go_on()
                self.assertTrue(self.simulation.runs()[-1]["right"], (name, seed, run))
