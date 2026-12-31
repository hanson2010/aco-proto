import json
import sqlite3
from unittest import mock

from aco.actions.rules import whole_group
from aco.graph.service import Graph
from aco.pkg import times
from aco.simulation.plant import Plant
from aco.simulation.service import Site

from .support import Airport, write_json, slow
from .test_signals import NOW, source

DATABASE, GATEWAY, CORE = "it:database:fids-01", "it:gateway:flight-info", "it:application:fids-core"
SEARCH, LAYOUT = "it:application:fids-search", "it:application:fids-layout"
HOST, CONVEYOR, LIGHTS = "it:host:a-01", "mec:conveyor:cv-t3-001", "mec:light-circuit:runway-edge"
LOW = [{"from_minute": 0, "load": "low"}]
SLOW = {"metrics": {"response_time": {"factor": 8}}}
RESTART = {"name": "重启", "tier": "T1", "when": {}, "targets": "cause", "most_targets": 1, "do": "restart",
           "undo": None, "interrupts": True, "steps": ["重启 {target}"], "wait_s": 60, "check_s": 60}


class Recovery(Airport):
    """Scenarios in which ACO may act."""

    def setUp(self):
        super().setUp()
        self.open()
        self.act()

    def runbook(self, name="restart", **changes):
        write_json(self.catalogue / f"runbooks/{name}.json", {**RESTART, **changes})

    def hung(self, target=SEARCH, **changes):
        """A service hangs until it is restarted. The cause is likely, and the risk of a restart is low."""
        fault = self.fault(target, [{"steps": 1, "types": ["gateway"], "delay_s": 20, **SLOW}], **SLOW, own_ms=800,
                           logs=[{"every_s": 10, "level": "error", "text": "无响应"}])
        self.change_file("faults/own", lambda content: content.update(ended_by=["restart"]))
        return self.scenario(**{"changes": [], "faults": [fault], "flight_load": LOW, **changes})

    def equipment(self, *resources):
        """Gives equipment a metric and a fault that a restart ends."""
        for kind in {resource.split(":")[1] for resource in resources}:
            write_json(self.catalogue / f"metrics/{kind}.json", {"speed": {
                "name": "速度", "unit": "m/s", "interval_s": 15, "abnormal": "low", "smallest_change": 0.2}})
            self.change_file("usual", lambda content: content.update(
                {kind: {"metrics": {"speed": {"usual": 2, "daily": 0, "noise": 0.01}}}}))
        logs = [{"every_s": 10, "level": "error", "text": "停止"}]
        faults = [{**self.fault(resource, metrics={"speed": {"to": 0}}, logs=logs), "spread": False}
                  for resource in resources]
        self.change_file("faults/own", lambda content: content.update(ended_by=["restart"]))
        return self.scenario(changes=[], traces=[], senders=list(resources), faults=faults)

    def start(self, name="configuration-fault", **options):
        self.result = self.simulation.run(name, **options)
        return self.result

    def approved(self, name="configuration-fault"):
        """Runs a scenario with an approved first action to its end and returns the action."""
        self.start(name)
        self.actions.approve(1, "Zhao")
        self.result = self.simulation.go_on()
        return self.actions.show(1)

    def kinds(self, number=1):
        return [step["kind"] for step in self.actions.show(number)["records"]]

    def reasons(self, **filters):
        return [item["reason"][0] for item in self.actions.work_orders(**filters)]

    def refused(self, call, *arguments):
        (key, _), = self.problems(call, *arguments)
        return key


class FirstStart(Airport):
    def test_advice_only_is_on_at_first(self):
        self.open()
        self.assertEqual(self.actions.mode(), {"mode": "advice", "person": None, "recorded": None})


class WaitingRuns(Recovery):
    def test_stopped_and_not_stopped_are_the_same(self):
        self.actions.set_mode("advice", "Li")
        self.assertEqual(self.start()["state"], "finished")  # nothing is waited for
        self.act()
        self.start()
        self.assertEqual((self.result["state"], self.result["at"], self.result["actions"]),
                         ("waiting", "2026-12-12T00:12:30Z", [2]))
        for minutes in (0.25, 3, 1):
            self.again()
            self.assertEqual(self.simulation.go_on(minutes=minutes)["state"], "waiting")
        self.again()
        self.assertEqual(self.simulation.go_on()["state"], "finished")

        def comparable(number):
            shown = self.incidents.show(number)
            return ([(item["resource"], item["metric"], item["started"], item["raised"], item["back"], item["ended"],
                      item["value"], item["count"]) for item in shown["alerts"]],
                    [(item["resource"], item["score"], item["kind"]) for item in shown["candidates"]], shown["until"])

        self.assertEqual(comparable(1), comparable(2))
        readings = [[tuple(row) for row in self.signals.store.rows(
            "SELECT point, at, arrived, value FROM signals_reading WHERE run = ?", run)] for run in (1, 2)]
        self.assertEqual(*readings)

    @slow
    def test_stop_while_alerts_are_counted(self):
        """The counts of readings in a row are not stored elsewhere."""
        self.run_scenario(self.scenario(operations=[]))
        whole = self.incidents.show(1)["alerts"]
        with mock.patch.object(type(self.actions), "step", lambda area, run, now, site: now % 25 == 0):
            run = self.start("changed")["run"]
            while self.simulation.runs()[-1]["state"] == "waiting":
                self.again()
                self.simulation.go_on()
        self.assertGreater(run, 1)
        parts = [alert for item in self.incidents.list(run) for alert in self.incidents.show(item["number"])["alerts"]]
        names = ("resource", "metric", "started", "raised", "value", "count")
        self.assertEqual([[item[name] for name in names] for item in whole if item["raised"] < "2026-12-12T00:12:30Z"],
                         [[item[name] for name in names] for item in parts])

    def test_cause_that_needs_confirmation(self):
        self.runbook()
        self.again()
        self.start(self.hung(traces=[], unreadable=[{"source": "logs", "at_minute": 1}]))
        incident = self.incidents.show(1)
        self.assertEqual((self.result["state"], incident["result"]), ("waiting", "to_confirm"))
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_cause")
        self.incidents.confirm_cause(1, SEARCH, "Zhao")
        self.simulation.go_on()
        self.assertEqual(self.actions.show(1)["state"], "verified")  # T1 needs no approval

    def test_stop_for_an_unknown_cause(self):
        name = self.unknown()
        self.assertEqual(self.start(name)["state"], "finished")  # as before, unless the run is started so
        self.start(name, ask=True)
        number, = self.result["causes"]
        self.assertEqual((self.result["state"], self.result["actions"], self.incidents.show(number)["result"]), ("waiting", [], "unknown"))
        self.assertEqual(self.actions.asked_at(number), self.signals.run(2)["now"])
        self.again()
        self.assertEqual(self.simulation.go_on()["state"], "finished")  # once for each incident, also after a new start
        self.start(name, ask=True)
        number, = self.result["causes"]
        self.incidents.confirm_cause(number, self.incidents.suggestion(number)["cause"], "Zhao")
        self.assertEqual(self.actions.asked(3), [])
        self.actions.set_mode("advice", "Li")
        self.assertEqual(self.start(name, ask=True)["state"], "finished")

    def checked(self, **options):
        """A run that stopped for the result of a check on site, with its incident and work order."""
        self.start(self.unknown(), ask=True, **options)
        number, = self.result["causes"]
        order = self.actions.check_cause(number, "Zhao")
        self.assertEqual(self.refused(self.actions.check_cause, number, "Zhao"), "refused.check_open")
        sent = self.signals.run(self.result["run"])["now"]
        self.again()
        self.result = self.simulation.go_on()
        self.assertEqual((self.result["state"], self.result["checks"], self.signals.run(self.result["run"])["now"] - sent), ("waiting", [order], 900))
        return number, order

    def test_check_on_site(self):
        self.runbook(when={})
        self.again()
        number, order = self.checked()
        self.assertEqual(self.reasons(), ["work_order.check_cause"])
        self.assertEqual(self.refused(self.actions.finish_order, order, "seen", "Zhao"), "refused.no_check_result")
        first = self.incidents.suggestion(number)["cause"]
        self.actions.finish_order(order, "not here", "Zhao", cause="unknown")
        self.assertEqual(self.incidents.checked(number), (first,))
        found = self.incidents.suggestion(number)
        others = [item for item in self.actions.work_orders(incident=number) if item["state"] == "open"]
        self.assertEqual([item["resource"] for item in others], [found["cause"]] if found else [])  # the next cause, if there is one

    def test_confirmed_on_site(self):
        number, order = self.checked()
        self.actions.finish_order(order, "it hangs", "Zhao", cause="right")
        self.assertEqual(self.incidents.show(number)["confirmed"]["by"], "Zhao")
        self.assertEqual(self.simulation.go_on()["state"], "finished")
        self.assertEqual(self.refused(self.actions.check_cause, number, "Zhao"), "refused.run_ended")

    def test_action_after_a_check(self):
        """The run goes on beyond the end of its scenario, so that the action can still be approved and checked."""
        self.start("stalled-feed", ask=True)
        order = self.actions.check_cause(1, "Zhao")
        self.assertEqual(self.simulation.go_on()["checks"], [order])
        self.actions.finish_order(order, "stalled", "Zhao", cause="right")
        for name in ("Zhao", "Sun")[:self.actions.show(1)["approvals_needed"]]:
            self.actions.approve(1, name)
        self.assertEqual(self.simulation.go_on()["state"], "finished")
        self.assertEqual((self.actions.show(1)["state"], self.incidents.show(1)["state"]), ("verified", "closed"))

    def test_result_while_the_run_goes_on(self):
        """The run stops for the approval, because the action waited for the cause."""
        self.start("stalled-feed", ask=True)
        order = self.actions.check_cause(1, "Zhao")
        self.simulation.go_on(minutes=2)
        self.actions.finish_order(order, "stalled", "Zhao", cause="right")
        found = self.simulation.go_on()
        self.assertEqual((found["state"], found["actions"], found["checks"]), ("waiting", [1], []))

    def test_confirmed_other_cause_makes_the_action_outdated(self):
        self.start()
        self.incidents.confirm_cause(1, GATEWAY, "Zhao")
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_outdated")
        self.assertEqual(self.simulation.go_on()["state"], "waiting")
        self.assertEqual([item["state"] for item in self.actions.list()], ["outdated", "rehearsed"])
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_outdated")

    def test_only_waiting_runs_go_on(self):
        self.assertEqual(self.refused(self.simulation.go_on), "refused.no_waiting_run")
        self.start("load-peak")
        self.assertEqual(self.refused(self.simulation.go_on, 1), "refused.run_not_waiting")
        self.start()
        self.assertEqual(self.refused(self.simulation.go_on, None, 0), "refused.bad_minutes")

    def test_longer_until_the_check_is_finished(self):
        self.start(self.scenario(minutes=14))
        self.actions.approve(1, "Zhao")
        self.assertEqual(self.simulation.go_on()["state"], "finished")
        self.assertEqual(self.kinds()[-1], "verified")


class Operations(Recovery):
    def normal_again(self, resource, metric, limit):
        """Seconds after the start of the run at which the last high value was read."""
        start = int(times.parse("2026-12-12T00:00:00Z").timestamp())
        return max(item.at - start for item in self.signals.readings(1, resource, metric, start, 2**40)
                   if item.value > limit)

    def test_fault_ends_with_its_delays_and_the_change_is_visible(self):
        self.approved()
        self.assertEqual(self.normal_again(DATABASE, "connections_used", 150), 750)
        self.assertEqual(self.normal_again(GATEWAY, "response_time", 500), 780)
        changes = self.signals.events(1, "change", DATABASE, 0, 2**40).items
        self.assertEqual([item.source for item in changes], ["changes", "actions"])
        self.assertEqual(changes[1].content["text"]["en"], "Set idle_timeout back to 60 s")

    def test_undo_brings_the_fault_back_until_its_planned_end(self):
        plant = self.plant()
        effect, at = plant.effects[0], plant.start + 750
        plant.operate("restore_setting", DATABASE, at)
        self.assertEqual([effect.active(at - 5), effect.active(at)], [True, False])
        plant.operate("apply_setting", DATABASE, at + 60)
        self.assertEqual([effect.active(at + 55), effect.active(at + 60), effect.active(plant.start + 1200)],
                         [False, True, False])

    def plant(self):
        return Plant(self.simulation.files, self.simulation.files.scenario("configuration-fault"), 1,
                     self.graph_area.paths())

    def test_wrong_target_or_operation_ends_nothing(self):
        plant = self.plant()
        plant.operate("restore_setting", GATEWAY, plant.start)
        plant.operate("restart", DATABASE, plant.start)
        self.assertTrue(all(effect.active(plant.start + 700) for effect in plant.effects))

    def test_rehearsal_stores_nothing_and_knows_no_later_events(self):
        plant = self.plant()
        run = self.signals.start_run(plant.start)
        at = plant.start + 750
        site = Site(self.simulation, plant, run, at)
        points = [(DATABASE, "connections_used")]
        count = lambda: [self.signals.store.rows(f"SELECT count(*) FROM signals_{table}")[0][0]
                         for table in ("reading", "event", "quarantine")]
        before = count()
        late = list(site.rehearse([], at, plant.start + 1500, points))  # the fault is planned to end at 20:00
        self.assertTrue(all(value > 150 for *_, value in late))
        good = list(site.rehearse([("restore_setting", DATABASE)], at, at + 120, points))
        self.assertEqual((len(good), max(value for *_, value in good) < 150), (8, True))
        early = Site(self.simulation, plant, run, plant.start + 300)  # before the fault begins
        self.assertTrue(all(value < 150 for *_, value in early.rehearse([], plant.start + 300, plant.start + 900, points)))
        self.assertEqual(count(), before)

    def test_faulty_files(self):
        for changes, item in (({"operations": [{"do": "explode", "result": "no_effect"}]}, "operations"),
                              ({"changes": [{"at_minute": 1, "resource": DATABASE, "text": "x", "setting": "y"}]},
                               "changes.setting")):
            (_, values), = self.problems(self.simulation.run, self.scenario(**changes))
            self.assertEqual(values["item"], item)
        self.change_file("faults/connection-leak", lambda content: content.update(ended_by=["explode"]))
        self.assertEqual(self.problems(self.simulation.run, "configuration-fault")[0][1]["item"], "ended_by")


class ChangeEvents(Airport):
    def test_setting_with_both_values(self):
        self.open()
        run = self.signals.start_run(NOW)
        base = {"kind": "change", "source": "changes", "resource": DATABASE, "at": times.text(NOW), "text": "x"}
        named = {"setting": "a", "before": "1", "after": {"en": "2", "zh-CN": "2"}}
        result = self.signals.take(run, [source("changes", ["change"]), {**base, "id": "1"}, {**base, "id": "2", **named},
                                         {**base, "id": "3", **named, "before": 5},
                                         {**base, "id": "4", "setting": "a"}])
        self.assertEqual((result["accepted"], result["quarantined"]), (3, 2))
        self.assertEqual([item.content for item in self.signals.events(run, "change", None, 0, NOW).items],
                         [{"text": "x"}, {"text": "x", **named}])


class Runbooks(Recovery):
    def wrong(self, **changes):
        self.runbook(**changes)
        content = json.loads((self.catalogue / "runbooks/restart.json").read_text(encoding="utf-8"))
        write_json(self.catalogue / "runbooks/restart.json",
                   {name: value for name, value in content.items() if value != "missing"})
        return [values["item"] for _, values in self.problems(
            type(self.actions), self.database, self.catalogue, self.graph_area, self.signals, self.incidents)]

    def test_checks_on_load(self):
        for changes, items in (
                ({"undo": "missing"}, ["undo"]), ({"check_s": "missing"}, ["check_s"]), ({"wait_s": 0}, ["wait_s"]),
                ({"most_targets": "missing"}, ["most_targets"]), ({"interrupts": "missing"}, ["interrupts"]), ({"do": "explode"}, ["do"]),
                ({"tier": "T3"}, ["tier"]), ({"do": "missing"}, ["tier"]), ({"steps": []}, ["steps"]),
                ({"targets": "trigger"}, ["when.trigger"]), ({"when": {"types": ["none"]}}, ["when.types"]),
                ({"when": {"colour": 1}}, ["when.colour"]), ({"when": {"criticality": ["P9"]}}, ["when.criticality"]), ({"extra": 1}, ["extra"]),
                ({"do": "restore_setting", "undo": "apply_setting", "undo_steps": ["x"]}, ["when.trigger"]),
                ({"do": "restore_setting", "undo": "apply_setting", "when": {"trigger": "setting"}}, ["undo_steps"])):
            self.assertEqual(self.wrong(**changes), items, changes)

    def test_settings_are_checked(self):
        write_json(self.catalogue / "actions.json", {"settled_s": 60})
        self.assertIn(("refused.bad_type_file", {"file": "actions.json", "item": "due_hours.P0"}), self.problems(
            type(self.actions), self.database, self.catalogue, self.graph_area, self.signals, self.incidents))

    def test_the_runbook_with_most_conditions(self):
        self.runbook("a-general")
        self.runbook("b-special", when={"types": ["application"], "kinds": ["degraded"]})
        self.again()
        choose = self.actions.runbooks.choose
        self.assertEqual(choose("application", "degraded", None), "b-special")
        self.assertEqual(choose("gateway", "degraded", None), "a-general")
        self.assertEqual([choose("application", "degraded", None, level) for level in ("P1", "P2", "P3")],
                         ["b-special", "restart-application", "restart-application"])
        self.assertEqual(choose("database", "degraded", {"text": "x"}), "a-general")
        self.assertEqual(choose("database", "degraded", {"text": "x", "setting": "y"}), "undo-configuration")


class Proposals(Recovery):
    def test_everything_is_explained(self):
        self.start()
        action = self.actions.show(1)
        self.assertEqual((action["cause"], action["targets"], action["tier"]), (DATABASE, [DATABASE], "T2"))
        self.assertEqual(action["steps"][0]["en"], "Set idle_timeout back to 60 s")
        self.assertEqual(action["undo_steps"][0]["zh-CN"], "将 idle_timeout 重新设为 0（永不超时）")
        self.assertIn("apt:service:flight-displays-east", action["services"])
        self.assertIn(GATEWAY, action["affected"])
        self.assertEqual(action["rehearsal"], {"recovered": True, "readings": 96, "outside": 0, "missing": 0})
        self.assertEqual(action["at"], "2026-12-12T00:12:30Z")

    def test_load_peak_gets_advice(self):
        self.start("load-peak")
        self.assertEqual((self.result["state"], self.kinds()), ("finished", ["proposed", "advised"]))
        order, = self.actions.work_orders()
        self.assertEqual((order["reason"][0], order["resource"], order["state"]), ("work_order.advice", CORE, "open"))
        self.assertIn("further instance", order["steps"][0]["en"])
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_advised")
        self.assertEqual(self.kinds()[-1], "refused")

    def test_no_rollback_without_the_earlier_value(self):
        change = {"at_minute": 8, "resource": DATABASE, "text": "变更"}
        self.start(self.scenario(changes=[change]))
        self.assertEqual((self.actions.list(), self.reasons()), ([], ["work_order.no_runbook"]))

    def test_unknown_cause(self):
        unreadable = [{"source": name, "at_minute": 1} for name in ("logs", "traces")]
        self.start(self.scenario(changes=[], unreadable=unreadable, faults=[self.fault(GATEWAY, **SLOW)]))
        order, = self.actions.work_orders()
        self.assertEqual((order["reason"][0], order["next_check"]),
                         ("work_order.unknown_cause", {"check": "log", "resource": GATEWAY}))

    def test_tier_is_raised_for_equipment(self):
        self.runbook()
        name = self.equipment(CONVEYOR)
        self.again()
        self.start(name)
        self.assertEqual((self.actions.show(1)["tier"], self.result["state"]), ("T2", "waiting"))
        self.incidents.confirm_cause(1, CONVEYOR, "Zhao")
        self.simulation.go_on(minutes=1)
        self.assertEqual(self.actions.show(1)["state"], "rehearsed")  # it still needs the approval
        self.actions.approve(1, "Zhao")
        self.simulation.go_on()
        self.assertEqual(self.actions.show(1)["state"], "verified")

    def test_safety_critical_targets_get_advice(self):
        self.runbook()
        name = self.equipment(LIGHTS)
        self.again()
        self.start(name)
        self.assertEqual((self.actions.show(1)["tier"], self.kinds()), ("T3", ["proposed", "advised"]))
        self.assertEqual(self.reasons(), ["work_order.advice"])
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.only_people")

    def test_rehearsal_that_fails(self):
        self.runbook()
        name = self.hung()
        self.change_file("faults/own", lambda content: content.update(ended_by=[]))
        self.again()
        self.start(name)
        self.assertEqual(self.kinds(), ["proposed", "rehearsal_failed"])
        self.assertEqual(self.reasons(), ["work_order.rehearsal_failed"])
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_rehearsal_failed")


class Checks(Recovery):
    """One test for each check before an action. Every refusal is recorded."""

    def recorded(self, key):
        last = self.actions.show(1)["records"][-1]
        self.assertEqual((last["kind"], last["person"], last["reason"][0]), ("refused", "Zhao", key))

    def test_advice_only(self):
        self.start()
        self.actions.set_mode("advice", "Wang")
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.advice_only")
        self.recorded("refused.advice_only")
        self.assertEqual((self.actions.mode()["mode"], self.actions.mode()["person"]), ("advice", "Wang"))

    def test_mode_is_changed_after_the_approval(self):
        self.start()
        self.actions.approve(1, "Zhao")
        self.actions.set_mode("advice", "Li")
        self.simulation.go_on()
        self.assertEqual(self.kinds()[-1], "not_allowed")
        self.assertEqual(self.reasons(), ["refused.advice_only"])

    def test_finished_run(self):
        self.start()
        self.simulation.go_on()
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_expired")
        self.recorded("refused.action_expired")
        self.assertEqual(self.reasons(), ["work_order.undecided"])

    def test_target_outside_the_scenario(self):
        self.runbook()
        name = self.hung(traces=[], unreadable=[{"source": "logs", "at_minute": 1}],
                         senders=[GATEWAY, CORE, SEARCH, LAYOUT])
        self.again()
        self.start(name)
        self.incidents.confirm_cause(1, DATABASE, "Zhao")  # it is not part of this scenario
        self.simulation.go_on()
        action = self.actions.show(2)
        self.assertEqual((action["targets"], action["state"]), ([DATABASE], "not_allowed"))
        self.assertEqual(self.reasons(), ["refused.action_outside"])

    def test_too_many_targets(self):
        self.runbook(targets="alerting", when={"types": ["application"]}, most_targets=2)
        self.again()
        self.start(self.three())
        self.assertEqual(self.kinds(), ["proposed", "not_allowed"])
        self.assertEqual(self.reasons(), ["refused.action_limit"])
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_not_allowed")

    def three(self):
        fault = self.fault(CORE, [{"steps": 1, "types": ["gateway"], "delay_s": 20, **SLOW}], **SLOW, own_ms=800,
                           logs=[{"every_s": 10, "level": "error", "text": "无响应"}])
        return self.scenario(changes=[], faults=[fault, {**fault, "target": SEARCH, "spread": False},
                                                 {**fault, "target": LAYOUT, "spread": False}])

    def test_whole_group(self):
        line = [f"mec:conveyor:cv-t3-00{number}" for number in range(1, 5)]
        resources = self.signals.resources
        self.assertEqual(whole_group(line, resources), "line-a")
        self.assertIsNone(whole_group(line[:3], resources))
        self.assertIsNone(whole_group([GATEWAY], resources))  # the only one with its tag is no group

    def test_whole_group_is_refused_whatever_the_limit(self):
        self.runbook(targets="alerting", when={"types": ["conveyor"]}, most_targets=99)
        name = self.equipment(*(f"mec:conveyor:cv-t3-00{number}" for number in range(1, 5)))
        self.again()
        self.start(name)
        self.assertIn("refused.action_group", self.reasons())
        self.assertTrue(all(item["state"] == "not_allowed" for item in self.actions.list()
                            if len(item["targets"]) == 4))

    def test_changed_targets_need_a_new_approval(self):
        self.start()
        self.actions.approve(1, "Zhao")
        path = next(path for path in (self.catalogue / "airport").glob("*.json")
                    if f'"{DATABASE}", "name"' in path.read_text(encoding="utf-8"))
        content = json.loads(path.read_text(encoding="utf-8"))
        next(item for item in content["resources"] if item["id"] == DATABASE)["safety_critical"] = True
        write_json(path, content)
        with Graph(self.database, self.catalogue) as graph:
            graph.load(self.catalogue / "airport", "airport", "Li")
        self.again()
        self.simulation.go_on()
        self.assertEqual([(item["state"], item["tier"]) for item in self.actions.list()],
                         [("outdated", "T2"), ("advised", "T3")])

    def test_not_approved(self):
        self.start()
        self.simulation.go_on(minutes=2)
        self.assertEqual(self.kinds(), ["proposed", "rehearsed"])

    def test_second_request(self):
        self.approved()
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_verified")
        self.recorded("refused.action_verified")
        self.assertEqual(self.kinds().count("started"), 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.actions.store.add("step", action=1, kind="started", at=0, recorded="x")

    def test_rejection(self):
        self.start()
        self.assertEqual(self.refused(self.actions.reject, 1, " ", "Zhao"), "refused.no_reason")
        self.actions.reject(1, "高峰期", "Zhao")
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.action_rejected")
        self.simulation.go_on()
        self.assertEqual(self.kinds(), ["proposed", "rehearsed", "rejected", "refused"])
        self.assertEqual(self.actions.show(1)["records"][2]["reason"], ["action.reason", {"text": "高峰期"}])
        self.assertEqual((self.reasons(), self.incidents.show(1)["state"]), (["work_order.rejected"], "open"))

    def test_names_and_numbers(self):
        self.start()
        self.assertEqual(self.refused(self.actions.approve, 1, " "), "refused.no_name")
        self.assertEqual(self.refused(self.actions.approve, 9, "Zhao"), "refused.unknown_action")
        self.assertEqual(self.refused(self.actions.set_mode, "act", ""), "refused.no_name")


class Execution(Recovery):
    def test_verified_rollback_closes_the_incident(self):
        action = self.approved()
        self.assertEqual(self.kinds(), ["proposed", "rehearsed", "approved", "started", "carried_out", "verified"])
        self.assertEqual([step["at"][14:19] for step in action["records"]][-2:], ["12:35", "16:35"])
        incident = self.incidents.show(1)
        self.assertEqual((incident["state"], incident["closed_by"], incident["recovery"]["action"]), ("closed", None, 1))
        self.assertEqual(incident["confidence"], 1)  # data from after the action does not change the ranking
        self.assertEqual(self.reasons(), [])
        self.assertTrue(self.result["score"]["right"])

    def test_restart_without_approval(self):
        self.runbook()
        name = self.hung()
        self.again()
        self.assertEqual(self.start(name)["state"], "finished")
        self.assertEqual(self.kinds(), ["proposed", "rehearsed", "started", "carried_out", "verified"])

    def test_restart_waits_in_advice_only_mode(self):
        self.runbook()
        name = self.hung()
        self.again()
        self.actions.set_mode("advice", "Li")
        self.start(name)
        self.assertEqual((self.kinds(), self.reasons()),
                         (["proposed", "rehearsed", "expired"], ["work_order.advice_only"]))

    def wrong(self, *operations):
        return self.scenario(operations=[{"do": do, "result": result} for do, result in operations])

    def test_action_without_effect_is_undone(self):
        self.approved(self.wrong(("restore_setting", "no_effect")))
        self.assertEqual(self.kinds()[-3:], ["carried_out", "check_failed", "undone"])
        self.assertEqual((self.reasons(), self.incidents.show(1)["state"]), (["work_order.undone"], "open"))
        changes = self.signals.events(1, "change", DATABASE, 0, 2**40).items
        self.assertEqual(changes[-1].content["text"]["en"], "Set idle_timeout to 0 (never) again")
        self.assertEqual(len(self.actions.list()), 1)  # it is not tried again

    def test_action_that_is_not_completed_is_undone(self):
        self.approved(self.wrong(("restore_setting", "not_completed")))
        self.assertEqual(self.kinds()[-3:], ["started", "not_completed", "undone"])

    def test_restart_without_effect(self):
        self.runbook()
        name = self.hung(operations=[{"do": "restart", "result": "no_effect"}])
        self.again()
        self.start(name)
        self.assertEqual((self.kinds()[-2:], self.reasons()),
                         (["check_failed", "not_recovered"], ["work_order.not_recovered"]))

    def test_failed_undo_blocks_the_resource(self):
        self.approved(self.wrong(("restore_setting", "no_effect"), ("apply_setting", "not_completed")))
        self.assertEqual((self.kinds()[-1], self.incidents.show(1)["urgent"]), ("undo_failed", True))
        self.assertEqual(self.actions.show(1)["blocked"], [DATABASE])
        self.start()
        self.assertEqual((self.actions.show(2)["state"], self.reasons(run=2)), ("not_allowed", ["refused.action_blocked"]))
        self.assertEqual(self.refused(self.actions.clear, DATABASE, "", "Zhao"), "refused.no_note")
        self.assertEqual(self.refused(self.actions.clear, GATEWAY, "x", "Zhao"), "refused.not_blocked")
        self.actions.clear(DATABASE, "已检查", "Zhao")
        self.assertEqual(self.start()["state"], "waiting")

    def test_program_that_stops_after_the_start(self):
        self.start()
        self.actions.approve(1, "Zhao")
        self.actions.record(self.actions.store.proposal(1), "started", self.signals.run(1)["now"])
        self.again()
        self.simulation.go_on()
        self.assertEqual(self.kinds(), ["proposed", "rehearsed", "approved", "started", "interrupted", "undone"])

    def test_broken_off_run(self):
        self.start()
        self.actions.approve(1, "Zhao")
        with mock.patch.object(self.incidents, "step", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.simulation.go_on()
        self.assertEqual((self.simulation.runs()[0]["state"], self.actions.show(1)["state"]), ("stopped", "expired"))

    def test_incident_merged_during_the_check(self):
        self.start()
        self.actions.approve(1, "Zhao")
        self.simulation.go_on(minutes=1)
        store = self.incidents.store
        other = store.add("incident", run=1, state="open", opened=0, first=0, latest=0, window_closed=1,
                          analysis=store.incident(1)["analysis"])
        store.db.execute("UPDATE incidents_alert SET incident = ?", (other,))
        store.update("incident", 1, state="merged", merged_into=other)
        self.simulation.go_on()
        self.assertEqual(self.kinds()[-1], "verified")
        self.assertEqual((store.incident(1)["state"], store.incident(other)["state"]), ("merged", "closed"))

    def test_incident_merged_before_the_decision(self):
        self.start()
        store = self.incidents.store
        other = store.add("incident", run=1, state="open", opened=0, first=0, latest=0, window_closed=1,
                          analysis=store.incident(1)["analysis"])
        store.db.execute("UPDATE incidents_alert SET incident = ?", (other,))
        store.update("incident", 1, state="merged", merged_into=other)
        self.assertEqual(self.refused(self.actions.approve, 1, "Zhao"), "refused.incident_merged")
        self.assertEqual(self.simulation.go_on()["state"], "waiting")
        self.assertEqual([(item["incident"], item["state"]) for item in self.actions.list()],
                         [(1, "outdated"), (other, "rehearsed")])

    def test_incident_closed_by_a_person_during_the_check(self):
        self.start()
        self.actions.approve(1, "Zhao")
        self.simulation.go_on(minutes=3)
        self.incidents.close(1, "Sun")
        self.simulation.go_on()
        self.assertEqual((self.kinds()[-1], self.incidents.show(1)["closed_by"]), ("verified", "Sun"))


class Records(Recovery):
    def test_records_cannot_be_changed(self):
        self.approved()
        self.actions.store.add("block", resource=DATABASE, action=1, state="blocked", recorded="x")
        for table in ("proposal", "step", "block", "mode"):
            for statement in (f"UPDATE actions_{table} SET number = 99", f"DELETE FROM actions_{table}"):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "not changed"):
                    self.actions.store.db.execute(statement)

    def test_history_of_one_action(self):
        self.approved()
        self.again()
        self.assertEqual([(step["kind"], step["at"][11:19], step["person"])
                          for step in self.actions.show(1)["records"]],
                         [("proposed", "00:12:30", None), ("rehearsed", "00:12:30", None), ("approved", "00:12:30", "Zhao"),
                          ("started", "00:12:35", None), ("carried_out", "00:12:35", None),
                          ("verified", "00:16:35", None)])

    def test_work_orders(self):
        self.start("load-peak")
        order, = self.actions.work_orders()
        self.assertEqual((order["created"], order["due"], order["overdue"]),
                         ("2026-12-12T00:12:15Z", "2026-12-12T01:12:15Z", False))
        self.signals.move_clock(1, int(times.parse(order["due"]).timestamp()) + 1)
        self.assertTrue(self.actions.work_order(1)["overdue"])
        self.assertEqual(self.refused(self.actions.finish_order, 1, None, "Zhao"), "refused.no_note")
        self.assertEqual(self.actions.work_order(1)["state"], "open")
        self.actions.finish_order(1, "已扩容", "Zhao")
        found = self.actions.work_order(1)
        self.assertEqual((found["state"], found["overdue"], found["note"], found["closed_by"]),
                         ("closed", False, "已扩容", "Zhao"))
        self.assertEqual(self.refused(self.actions.finish_order, 1, "x", "Zhao"), "refused.work_order_closed")
        self.assertEqual(self.refused(self.actions.work_order, 9), "refused.unknown_work_order")

    def test_same_reason_once(self):
        self.start("load-peak")
        proposal = self.actions.store.proposal(1)
        self.actions.order(proposal, "work_order.advice", 0, steps=True)
        self.assertEqual(len(self.actions.work_orders()), 1)
        self.actions.order(proposal, "work_order.rejected", 0, steps=True)
        order, = self.actions.work_orders()  # the open one is changed
        self.assertEqual([item["reason"][0] for item in order["changes"]], ["work_order.advice", "work_order.rejected"])
        self.actions.finish_order(1, "已扩容", "Zhao")
        self.actions.order(proposal, "work_order.again", 0, steps=True)
        self.assertEqual(len(self.actions.work_orders()), 2)

    def test_what_is_urgent_stays_on_top(self):
        self.start("load-peak")
        proposal, now = self.actions.store.proposal(1), self.actions._now(1)
        before = self.actions.work_order(1)
        self.actions.order(proposal, "work_order.undo_failed", now, urgent=True)
        self.actions.order(proposal, "work_order.rejected", now + 60, steps=True)
        order, = self.actions.work_orders()
        self.assertEqual((order["reason"][0], order["urgent"], order["steps"]), ("work_order.undo_failed", True, before["steps"]))
        self.assertEqual(len(order["changes"]), 3)
        self.assertLessEqual(times.parse(order["due"]).timestamp(), now + 3600)


class WholeChain(Recovery):
    def test_recovery_before_the_fault_would_end(self):
        for seed in (1, 2, 3):
            run = self.start(seed=seed)["run"]
            action = self.actions.waiting(run)[0]
            self.simulation.go_on(minutes=3)
            self.actions.approve(action, "Zhao")
            self.simulation.go_on()
            last = self.actions.show(action)["records"][-1]
            self.assertEqual(last["kind"], "verified")
            self.assertLess(last["at"], "2026-12-12T00:20:00Z")

    @slow
    def test_every_incident_is_looked_after(self):
        """A verified recovery or a work order, whatever happens."""
        for name in ("configuration-fault", "load-peak", self.hung(), self.scenario(minutes=11.5),
                     self.scenario(changes=[]), self.scenario(unreadable=[{"source": "changes", "at_minute": 1}])):
            run = self.start(name)["run"]
            while self.simulation.runs()[-1]["state"] == "waiting":
                self.simulation.go_on()
            for incident in self.incidents.list(run):
                if incident["state"] == "open":
                    self.assertTrue(self.actions.work_orders(incident=incident["number"]), name)
