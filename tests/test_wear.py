"""Normal values for the load, slow declines, condition, time left, and the equipment scenarios."""
import random
import statistics
import unittest
from unittest import mock

from aco.incidents import wear
from aco.pkg import times
from aco.simulation.service import Simulation

from .support import BELT, DAY, HOUR, NOW, Airport, BeltReadings, write_json, slow

STANDBY, COLLECTOR = "mec:conveyor:cv-t3-005", "it:switch:core-b"
CONTROLLER = "mec:controller:baggage-1"
WEAR = ("motor_current", "vibration", "temperature", "belt_tension")


def hours_of_wear(seed, growth, noise=0.02, level=2.0, days=14):
    """Excess over normal for each hour until day `days`. growth(day): share of the level, from day 7 on."""
    chance = random.Random(seed)
    drift = [chance.gauss(0, noise) for _ in range(days + 1)]
    return {hour * HOUR: level * (growth(max(0, hour / 24 - 7)) + drift[hour // 24] + chance.gauss(0, 0.02))
            for hour in range(1, days * 24 + 1)}


class Rule(unittest.TestCase):
    LEAST = 0.2  # 10% of the level

    def first_report(self, hours, days=14):
        """The day after the start of the wear on which a decline is reported first, or None."""
        for hour in range(7 * 24 + 1, days * 24 + 1):
            found = wear.days(hours, hour * HOUR)
            if wear.steady(found, wear.recent(hours, hour * HOUR), self.LEAST):
                return hour / 24 - 7
        return None

    def test_wear_is_always_found_within_days(self):
        for growth in (lambda day: 0.7 * day / 7, lambda day: 0.7 * (day / 7) ** 2):
            found = [self.first_report(hours_of_wear(seed, growth)) for seed in range(40)]
            self.assertNotIn(None, found)
            self.assertTrue(1.5 <= min(found) and max(found) <= 6, (min(found), max(found)))

    def test_no_wear_is_never_reported(self):
        for growth in (lambda day: 0, lambda day: 0.7 * day if day < 1 else 0, lambda day: 0.3 if day else 0):
            self.assertEqual({self.first_report(hours_of_wear(seed, growth, 0.01)) for seed in range(40)}, {None})

    def test_a_day_without_enough_hours(self):
        hours = {hour: value for hour, value in hours_of_wear(1, lambda day: 0.7 * day / 7).items()
                 if not 11 * DAY < hour <= 12 * DAY}
        found = wear.days(hours, 14 * DAY)
        self.assertIsNone(found[2])
        self.assertFalse(wear.steady(found, 1, self.LEAST))
        self.assertIsNone(wear.time_left(found, 1, self.LEAST))

    def left(self, growth, seeds, day):
        """Shares of the estimates in which the limit at 2.25 of excess is reached within the range, and sooner."""
        within = sooner = stated = 0
        true = next(number / 100 for number in range(3000) if 2.0 * growth(number / 100) >= 2.25) - day
        for seed in range(seeds):
            hours = hours_of_wear(seed, growth)
            found = wear.days(hours, round((7 + day) * DAY))
            left = wear.time_left(found, 2.25 - found[0], self.LEAST)
            if left is None:  # a day was less bad than the one before
                continue
            stated += 1
            earliest, latest = left
            self.assertLessEqual(earliest, latest or 99)
            within += earliest <= true <= (latest or 99)
            sooner += true < earliest
        self.assertGreater(stated, seeds / 2)
        return within / stated, sooner / stated

    def test_time_left(self):
        for day in (4, 5, 6, 7):
            self.assertGreaterEqual(self.left(lambda day: 0.7 * day / 7, 60, day)[0], 0.95, day)
            within, sooner = self.left(lambda day: 0.7 * (day / 7) ** 2, 60, day)
            self.assertGreaterEqual(within, 0.7, day)
            self.assertAlmostEqual(within + sooner, 1)  # with faster wear it is never later than stated

    def test_time_left_needs_three_days(self):
        self.assertIsNone(wear.time_left([0.5, 0.3, 0.2, 0.25, 0, 0, 0, 0], 1, self.LEAST))
        self.assertIsNotNone(wear.time_left([0.5, 0.3, 0.2, 0.1, 0.1, 0, 0, 0], 1, self.LEAST))


class Belts(BeltReadings):
    def condition(self, resource=BELT, now=NOW):
        self.signals.move_clock(self.number, max(now, self.signals.run(self.number)["now"]))
        return self.incidents.condition(self.number, resource)[0]

    def normal(self, name="motor_current", now=NOW):
        metric = self.signals.known[BELT][name]
        return self.incidents.normals.normal(self.number, BELT, name, metric, now)

    def range(self, at, name="motor_current"):
        return self.incidents.normals.range(self.number, BELT, name, self.signals.known[BELT][name], at, at)

    # --- normal values

    def test_normal_value_follows_the_load(self):
        self.write(NOW - 7 * DAY, NOW)
        found = self.normal()
        self.assertAlmostEqual(found["level"], 9, 1)
        self.assertAlmostEqual(found["per_load"], 9 * 0.0125, 2)
        self.write(NOW, NOW + 300, load=2, motor_current=1.1)  # twice the load explains more current
        self.assertFalse(self.range(NOW).outside(9 * (1 + 0.0125 * 12)))
        self.assertTrue(self.range(NOW).usual)

    def test_fixed_after_seven_days(self):
        self.write(NOW - 7 * DAY, NOW)
        self.go(NOW, NOW + 2 * HOUR)
        before = self.normal(now=NOW + HOUR)
        self.write(NOW + 2 * HOUR, NOW + 8 * DAY, motor_current=1.5)
        self.incidents.normals.known.clear()
        self.assertEqual(self.normal(now=NOW + 8 * DAY), before)
        rows = self.incidents.store.rows("SELECT * FROM incidents_normal")
        self.assertEqual({(row["metric"], row["fixed"]) for row in rows}, {(name, 1) for name in WEAR})

    def test_standstill_is_left_out(self):
        self.write(NOW - 7 * DAY, NOW - 3 * DAY)
        self.write(NOW - 3 * DAY, NOW, speed=0, load=0, motor_current=0, vibration=0)
        self.assertAlmostEqual(self.normal()["level"], 9, 1)
        self.write(NOW, NOW + 300, speed=0, motor_current=3)
        self.assertIsNone(self.range(NOW))

    def test_learning_uses_fixed_limits(self):
        self.write(NOW - 2 * DAY, NOW + 300)
        self.assertIsNone(self.normal())
        self.assertEqual((self.range(NOW).high, self.range(NOW).usual), (14.5, False))
        found = self.condition()
        self.assertEqual((found["value"], found["reason"]), (None, "learning"))

    # --- condition

    def test_condition_names_its_parts(self):
        self.write(NOW - 7 * DAY, NOW)
        self.assertGreater(self.condition()["value"], 0.97)
        self.write(NOW, NOW + DAY + 1, vibration=1.5)
        found = self.condition(now=NOW + DAY)
        parts = {part["metric"]: part["share"] for part in found["parts"]}
        self.assertEqual(found["value"], parts["vibration"])
        self.assertAlmostEqual(found["value"], 1 - 1.075 / (4.5 - 2.15), 1)
        self.assertGreater(parts["temperature"], 0.97)
        self.assertEqual(found["no_estimate"], "no_decline")

    def test_condition_is_unknown(self):
        self.write(NOW - 7 * DAY, NOW + 1)
        self.write(NOW - 7 * DAY, NOW + 1, STANDBY, speed=0, load=0, motor_current=0)
        self.assertEqual(self.condition(STANDBY)["reason"], "standing")
        self.signals.take(self.number, [{"kind": "source", "source": "belts", "at": times.text(NOW), "covers": ["metric"],
                                         "resources": [BELT, STANDBY], "state": "readable"}])
        self.write(NOW + 300, NOW + HOUR, leave_out=("vibration",))
        self.assertEqual(self.condition(now=NOW + HOUR)["reason"], "missing")
        for language, texts in (("en", ("unknown, it stood still", "unknown, current readings are missing")),
                                ("zh-CN", ("停止状态", "缺少当前读数"))):
            output = self.run_aco("condition", "--lang", language)[1]
            for text in texts:
                self.assertIn(text, output)
        self.assertEqual(self.problems(self.incidents.condition, self.number, "it:database:fids-01")[0][0],
                         "refused.no_wear")

    def test_bad_quality_raises_no_alert_and_counts_as_missing(self):
        self.write(NOW - 7 * DAY, NOW)
        self.go(NOW, NOW + 2 * HOUR, quality="bad", temperature=60)
        kinds = {row["kind"] for row in self.incidents.store.rows("SELECT kind FROM incidents_alert")}
        self.assertEqual(kinds, {"missing"})
        self.assertIn("bad readings, not used", self.run_aco("evidence", BELT)[1])

    # --- declines

    def decline(self, until=4 * DAY):
        self.write(NOW - 7 * DAY, NOW)
        share = lambda at: max(0, at - NOW) / DAY  # noqa: E731
        self.go(NOW, NOW + until, vibration=lambda at: 1 + 0.1 * share(at), motor_current=lambda at: 1 + 0.015 * share(at))
        return self.incidents.list(self.number)

    @slow
    def test_one_incident_one_decline_and_a_new_start(self):
        found, = self.decline()
        self.assertEqual((found["cause"], found["cause_kind"], found["result"]), (BELT, "declining", "to_confirm"))
        shown = self.incidents.show(found["number"])
        declining, = (alert for alert in shown["alerts"] if alert["kind"] == "declining")
        self.assertEqual({item["metric"] for item in declining["declining"]}, {"motor_current", "vibration"})
        self.assertTrue(all(item["normal"] < item["value"] < item["limit"] for item in declining["declining"]))
        self.assertGreater(len(shown["alerts"]), 1)  # alerts on other days joined the incident
        before = self.condition(now=NOW + 4 * DAY - 300)
        self.assertIsNotNone(before["left"])
        for language, text in (("en", "is expected to reach its limit between"), ("zh-CN", "之间达到限值")):
            self.assertIn(text, self.run_aco("condition", "--lang", language)[1])
        self.assertIn("slowly getting worse", self.run_aco("incident", "1")[1])

        # A work order is closed with a replaced bearing.
        order = self.actions.store.add("work_order", run=self.number, incident=1, reason='["work_order.declining", {}]',
                                       steps="[]", resource=BELT, team='"x"', created=NOW, due=NOW)
        self.assertEqual(self.problems(self.actions.finish_order, order, "Done", "Zhao", " ")[0][0], "refused.no_part")
        self.assertEqual(self.run_aco("finish", str(order), "--note", "Done", "--replaced", "Drive bearing")[0], 0)
        self.assertIn("Replaced: Drive bearing", self.run_aco("work-order", str(order))[1])
        self.incidents.normals.forget(self.number, BELT)
        begun = NOW + 4 * DAY
        found = self.condition(now=begun)
        self.assertEqual((found["reason"], found["replaced"][0]["part"]), ("learning", "Drive bearing"))
        self.go(begun, begun + 3 * DAY + 2 * HOUR, vibration=1.2)  # the new bearing is a little louder
        after = self.condition(now=begun + 3 * DAY + HOUR)
        self.assertGreater(after["value"], 0.97)
        kept = self.incidents.store.rows("SELECT DISTINCT since FROM incidents_normal")
        self.assertEqual(len(kept), 2)
        active = self.incidents.store.rows("SELECT * FROM incidents_alert WHERE ended IS NULL")
        self.assertEqual([tuple(row) for row in active], [])
        self.assertIn("Drive bearing replaced", self.run_aco("condition", BELT)[1])

    def test_load_explains_it(self):
        self.write(NOW - 7 * DAY, NOW)
        rising = lambda at: 1 + 0.1 * max(0, at - NOW) / DAY  # noqa: E731

        def current(at):
            load = 12 + 8 * ((at // HOUR) % 24 - 12) / 12
            return (1 + 0.0125 * load * rising(at)) / (1 + 0.0125 * load)
        self.go(NOW, NOW + 5 * DAY, load=rising, motor_current=current)
        self.assertEqual(self.incidents.list(self.number), [])

    def test_saved_and_continued(self):
        self.write(NOW - 7 * DAY, NOW)
        worse = lambda at: 1 + 0.1 * max(0, at - NOW) / DAY  # noqa: E731
        self.go(NOW, NOW + 2 * DAY, vibration=worse)
        self.incidents.save(self.number)
        self.again()
        self.go(NOW + 2 * DAY, NOW + 4 * DAY, vibration=worse)
        found, = self.incidents.list(self.number)
        self.assertEqual(found["cause_kind"], "declining")


class WearDefinition(Airport):
    def test_wrong_definitions_are_refused(self):
        original = (self.catalogue / "metrics/conveyor.json").read_bytes()
        for changes in ({"wear": {}}, {"wear": {"rise_share": 0}}, {"wear": {"rise_share": 1, "load": "none"}},
                        {"wear": {"rise_share": 1, "running": {"metric": "speed"}}}, {"wear": {"rise_share": 1, "x": 1}},
                        {"abnormal": "both"}, {"shows": "state"}):
            (self.catalogue / "metrics/conveyor.json").write_bytes(original)
            self.change_file("metrics/conveyor", lambda content: content["vibration"].update(changes))
            (key, values), = self.problems(self.open)
            self.assertEqual((key, values["file"], values["item"]),
                             ("refused.bad_type_file", "conveyor.json", "vibration.wear"), changes)


class Equipment(Airport):
    """The scenarios with one line of conveyors."""
    SENDERS = [CONTROLLER, *(f"mec:conveyor:cv-t3-{number:03}" for number in range(1, 5))]

    @slow
    def test_wear(self):
        self.quick(self.SENDERS)
        shown = self.run_scenario("conveyor-wear")
        self.assertTrue(self.result["score"]["right"], self.result)
        declining, = (alert for alert in shown["alerts"] if alert["kind"] == "declining")
        self.assertEqual({item["metric"] for item in declining["declining"]}, {"motor_current", "vibration"})
        raised = (times.parse(declining["raised"]).timestamp() - NOW) / DAY
        self.assertTrue(2 < raised < 5, raised)
        self.assertFalse(any(alert["kind"] == "over_limit" for alert in shown["alerts"]))
        self.assertEqual(self.actions.work_orders(incident=1)[-1]["reason"][0], "work_order.standby_alert")  # no data of it
        left = self.incidents.condition(1, BELT)[0]["left"]
        true = 7 + (4.5 - 2.15 - 1.5) / (1.5 / 7)  # days from the start until vibration reaches its limit
        earliest, latest = ((times.parse(left[name]).timestamp() - NOW) / DAY for name in ("earliest", "latest"))
        self.assertTrue(7 < earliest < true < latest, (earliest, true, latest))
        self.incidents.confirm_cause(1, BELT, "Zhao")
        for command in (("incident", "1"), ("condition", BELT), ("work-orders",)):
            for language in ("en", "zh-CN"):
                self.assertEqual(self.run_aco(*command, "--lang", language)[::2], (0, ""))

    @slow
    def test_no_decline(self):
        self.quick(self.SENDERS)
        for name in ("conveyor-week", "conveyor-more-load", "conveyor-one-day"):
            shown = self.run_scenario(name)
            self.assertTrue(self.result["score"]["right"], (name, self.result))
            self.assertNotIn("declining", {alert["kind"] for alert in shown["alerts"]} if shown else {})

    def stopped_after(self, minutes, name):
        """Runs a scenario that stops after some minutes, as if it waited for people."""
        go = Simulation._go

        def stop(area, plant, run, since, _, *rest):
            return go(area, plant, run, since, since + minutes * 60, *rest)
        with mock.patch.object(Simulation, "_go", stop):
            return self.simulation.run(name)

    @slow
    def test_connection_lost(self):
        self.open()
        self.collection.load("Li")
        shown = self.run_scenario("conveyor-connection")
        self.assertTrue(self.result["score"]["right"], self.result)
        alert, = shown["alerts"]
        self.assertEqual((alert["resource"], len(alert["behind"])), (COLLECTOR, 16))
        since = int(times.parse("2026-12-12T00:30:00+08:00").timestamp())
        found = [item for item in self.signals.readings(1, BELT, "load", since, since + 2 * HOUR - 1, 2**62)]
        self.assertEqual([item.at for item in found], list(range(since, since + 2 * HOUR, 60)))
        self.assertEqual({item.arrived for item in found}, {since + 2 * HOUR})
        self.assertRegex(self.run_aco("evidence", BELT)[1], r"117 readings arrived late")
        told = [item for item in self.graph_area.people.sent(run=1)
                if item["person"] == "Zhao" and not item["reason"].startswith("escalated")]
        self.assertEqual([item["reason"].split(":")[0] for item in told], ["new", "order"])  # the incident, and its work order when it was overdue
        rows = [tuple(row) for row in self.signals.store.rows(
            "SELECT point, at, value, quality FROM signals_reading WHERE run = 1 ORDER BY point, at")]
        # The same run, stopped while the connection is lost, and continued by another start of the program.
        self.assertEqual(self.stopped_after(60, "conveyor-connection")["state"], "waiting")
        self.again()
        self.assertTrue(self.simulation.go_on()["score"]["right"])
        self.assertEqual([tuple(row) for row in self.signals.store.rows(
            "SELECT point, at, value, quality FROM signals_reading WHERE run = 2 ORDER BY point, at")], rows)

    @slow
    def test_late_abnormal_reading_raises_no_alert(self):
        self.change_file("scenarios/conveyor-connection", lambda content: content.update(faults=[
            {"fault": "own", "target": BELT, "at_minute": 60, "minutes": 60}]))
        write_json(self.catalogue / "faults/own.json", {"name": "故障", "target": {"metrics": {"vibration": {"factor": 2}}}})
        self.open()
        self.collection.load("Li")
        shown = self.run_scenario("conveyor-connection")
        self.assertEqual([alert["kind"] for alert in shown["alerts"]], ["missing"])
        found = self.signals.evidence(1, BELT, NOW, NOW + 4 * HOUR)["metrics"]
        self.assertGreater(next(item["highest"] for item in found if item["metric"] == "vibration"), 3.5)

    @slow
    def test_gap_of_more_than_72_hours(self):
        self.quick(self.SENDERS)
        self.change_file("scenarios/conveyor-connection", lambda content: content.update(
            minutes=81 * 60, connection_lost=[{"at_minute": 60, "minutes": 78 * 60}]))
        self.run_scenario("conveyor-connection")
        load = self.signals.evidence(1, BELT, NOW, NOW + 81 * HOUR)["metrics"][0]
        gap, = load["gaps"]
        self.assertEqual((times.parse(gap["since"]).timestamp(), times.parse(gap["until"]).timestamp() // HOUR),
                         (NOW + HOUR, NOW // HOUR + 6))
        self.assertIn("No readings from 12 Dec 2026 01:00:00", self.run_aco("evidence", BELT)[1])

    @slow
    def test_silent_controller(self):
        self.change_file("scenarios/conveyor-week", lambda content: content.update(
            minutes=30, silent=[{"resource": CONTROLLER, "at_minute": 10}]))
        self.open()
        self.collection.load("Li")
        alert, = self.run_scenario("conveyor-week")["alerts"]
        self.assertEqual((alert["resource"], alert["behind"]), (CONTROLLER, [*self.SENDERS[1:], "mec:sorter:st-1"]))

    @slow
    def test_same_seed_same_readings(self):
        self.quick(self.SENDERS)
        self.change_file("scenarios/conveyor-week", lambda content: content.update(minutes=60))
        found = []
        for seed in (1, 1, 2):
            self.simulation.run("conveyor-week", seed=seed)
            found.append([tuple(row) for row in self.signals.store.rows(
                "SELECT point, at, value FROM signals_reading WHERE run = ? ORDER BY point, at", len(found) + 1)])
        self.assertEqual(found[0], found[1])
        self.assertNotEqual(found[0], found[2])

    def test_wrong_scenarios_are_refused(self):
        self.open()
        self.assertEqual(self.problems(self.simulation.run, "conveyor-week")[0][0], "refused.no_points")
        self.collection.load("Li")
        original = (self.catalogue / "scenarios/conveyor-week.json").read_bytes()
        for changes, item in (({"step_s": 7}, "step_s"), ({"step_s": 0}, "step_s"), ({"step_s": "60"}, "step_s"),
                              ({"step_s": 120}, "step_s (controller.answer_time)"), ({"through_points": 1}, "through_points"),
                              ({"connection_lost": [{"at_minute": 1}]}, "connection_lost"),
                              ({"connection_lost": {}}, "connection_lost")):
            (self.catalogue / "scenarios/conveyor-week.json").write_bytes(original)
            self.change_file("scenarios/conveyor-week", lambda content: content.update(changes))
            (_, values), = self.problems(self.simulation.run, "conveyor-week")
            self.assertEqual((values["file"], values["item"]), ("conveyor-week.json", item))
        usual = (self.catalogue / "usual.json").read_bytes()
        for changes, item in (({"follows": {"metric": "none", "per_unit": 1}}, "follows"), ({"follows": {}}, "follows"),
                              ({"follows": {"metric": "vibration", "per_unit": 1}}, "follows"),
                              ({"standby": "x"}, "standby"), ({"day_to_day": None}, "day_to_day")):
            (self.catalogue / "usual.json").write_bytes(usual)
            self.change_file("usual", lambda content: content["conveyor"]["metrics"]["vibration"].update(changes))
            (_, values), = self.problems(self.open)
            self.assertEqual((values["file"], values["item"]), ("usual.json", f"conveyor.vibration.{item}"))

    @slow
    def test_progress(self):
        self.quick(self.SENDERS)
        self.change_file("scenarios/conveyor-week", lambda content: content.update(minutes=2 * 1440))
        seen = []
        self.simulation.progress = lambda *day: seen.append(day)
        self.simulation.run("conveyor-week")
        self.assertEqual(seen, [(1, 2), (2, 2)])


class Readings(unittest.TestCase):
    def test_plain_calculations(self):
        self.assertEqual(wear.hour_of(3600), 3600)
        self.assertEqual(wear.hour_of(3601), 7200)
        self.assertEqual(wear.by_hour([(1, 1), (3600, 3), (3601, 9)]), {3600: 2, 7200: 9})
        self.assertAlmostEqual(wear.spread([1, 2, 3, 4, 100]), 1.4826 * statistics.median([2, 1, 0, 1, 97]))
