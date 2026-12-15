"""People in the areas: counts without persons, the forecast, and advice before crowding."""
import json
import sqlite3

from aco.incidents.service import Incidents
from aco.pkg import times
from aco.simulation.plant import Plant

from .support import DAY, HOUR, NOW, Airport
from .test_flights import E01, MORNING, flight

PIER, HALL = "apt:area:east-pier", "apt:area:departures-hall"
COUNTER = "it:people-counter:east-pier"
STEP, AHEAD = 300, 1800


class Counted(Airport):
    """A run with flights and counts that the test writes itself."""

    def setUp(self):
        super().setUp()
        self.open()
        self.number = self.signals.start_run(MORNING)
        self.people = self.signals.passengers
        self.signals.take(self.number, [{"kind": "source", "source": "counters", "at": times.text(MORNING), "covers": ["metric"],
                                         "resources": [COUNTER], "state": "readable"}])

    def plan(self, *flights, confirmed=MORNING):
        self.signals.flights.set_plan(self.number, NOW, NOW + 2 * DAY, flights, confirmed)

    def count(self, value=100, at=MORNING, **changes):
        return {"kind": "metric", "source": "counters", "resource": COUNTER, "metric": "people", "at": times.text(at),
                "value": value, "unit": "count", "quality": "good", **changes}

    def take(self, *events):
        return self.signals.take(self.number, events)

    def at(self, now, value=None):
        """The run goes on to this time, with a new count and up-to-date flights."""
        self.signals.move_clock(self.number, now)
        self.signals.flights.update(self.number, now)
        if value is not None:
            self.take(self.count(value, now))
        self.incidents.crowding.step(self.number, now)

    def forecast(self, area=PIER):
        return self.people.make(self.number)[area]

    def values(self):
        return [item["value"] for item in self.forecast()["values"]]


class Counts(Counted):
    def test_a_silent_counter_is_unknown_not_zero(self):
        self.take(self.count(120))
        shown, = self.incidents.crowding.areas(self.number)
        self.assertEqual((shown["area"], shown["people"], shown["queue"], shown["limit"]), (PIER, 120, None, 1800))
        self.signals.move_clock(self.number, MORNING + HOUR)
        shown, = self.incidents.crowding.areas(self.number)
        self.assertEqual((shown["people"], shown["counted"]), (None, times.text(MORNING)))
        self.assertIn("unknown people", self.run_aco("areas")[1])
        self.take(self.count(0, MORNING + HOUR))
        self.assertEqual(self.people.present(self.number)[PIER]["people"], 0)

    def test_data_about_a_person_is_refused(self):
        secret = "Zhang"
        records = [self.count(name=secret), self.count(document=secret, image=secret), self.count(unit=secret),
                   self.count(metric=secret), self.count(resource=PIER, name=secret), self.count(resource=secret),
                   {**self.count(), "at": secret}, self.count(quality=secret), self.count(value={"name": secret}),
                   {"kind": "log", "source": "counters", "id": "1", "resource": COUNTER, "at": times.text(MORNING),
                    "level": "info", "text": secret}]
        self.assertEqual(self.take(*records), {"accepted": 0, "repeated": 0, "quarantined": len(records)})
        found = self.signals.quarantine(self.number)
        self.assertEqual([item["values"] for item in found[:4]], [
            {"fields": "name"}, {"fields": "document, image"}, {"field": "unit"}, {"field": "metric"}])
        self.assertEqual({item["content"] for item in found}, {None})
        dump = "\n".join(sqlite3.Connection.iterdump(self.signals.store.db))
        self.assertNotIn(secret, dump)
        self.assertIn("Nothing of its content was stored", self.run_aco("quarantine")[1])
        self.assertEqual(self.people.present(self.number)[PIER]["people"], None)

    def test_other_rejected_data_keeps_its_content(self):
        self.take({"kind": "metric", "source": "a", "resource": "it:none:1", "metric": "x", "at": times.text(MORNING)})
        self.assertEqual(self.signals.quarantine(self.number)[0]["content"]["metric"], "x")

    def test_simulated_people(self):
        self.own_scenario("crowded-pier")
        files = self.simulation.files
        content, usual = files.scenario("crowded-pier"), files.scenario("configuration-fault")

        def readings(scenario, seed):
            plant = Plant(files, scenario, seed, self.graph_area.paths())
            return [item for at in range(plant.start, plant.start + 1800, plant.step) for item in plant.events(at)]
        self.assertEqual(readings(content, 1), readings(content, 1))
        self.assertNotEqual(readings(content, 1), readings(content, 2))
        both = readings({**usual, "senders": [*usual["senders"], COUNTER]}, 1)
        name = ("resource", "metric", "at", "value")
        self.assertEqual([[item.get(key) for key in name] for item in both if item.get("resource") != COUNTER and item["kind"] == "metric"],
                         [[item.get(key) for key in name] for item in readings(usual, 1) if item["kind"] == "metric"])
        self.assertEqual(sum(item.get("resource") == COUNTER for item in both), 6 * 3)  # no logs


class Forecast(Counted):
    def test_the_forecast_rises_before_the_counts(self):
        """Passengers enter the pier from 130 to 50 minutes before their flight and leave it from 35 to 10."""
        self.plan(*(flight(f"A{place}", "departure", MORNING + 130 * 60, passengers=160) for place in range(4)))
        self.take(self.count(0))
        self.assertEqual(self.values(), [40, 80, 120, 160, 200, 240])
        last = self.forecast()["values"][-1]
        self.assertEqual((last["at"], last["low"], last["high"]), (MORNING + AHEAD, 180, 300))
        self.assertEqual(self.forecast()["values"][0]["low"], 0)  # at least 50 people
        self.assertTrue(self.forecast()["assumed"])
        self.assertEqual(self.people.present(self.number)[PIER]["people"], 0)

    def test_a_delay_moves_the_forecast(self):
        planned = MORNING + 140 * 60
        self.plan(flight("A1", "departure", planned, passengers=160))
        self.assertEqual(self.values()[-1], 40)
        self.signals.flights.update(self.number, MORNING, [(MORNING - 60, "A1", "expected", planned + HOUR)])
        self.assertEqual(self.values(), [0] * 6)
        self.signals.move_clock(self.number, MORNING + HOUR)
        self.signals.flights.update(self.number, MORNING + HOUR)
        self.assertEqual(self.values()[-1], 40)

    def test_who_is_already_there_stays_there(self):
        planned = MORNING + 45 * 60
        self.plan(flight("A1", "departure", planned, passengers=100))
        self.assertEqual(self.values()[-1], 20)  # 15 minutes before the flight
        self.signals.flights.update(self.number, MORNING, [(MORNING - 60, "A1", "expected", planned + HOUR)])
        self.assertEqual(self.values(), [100] * 6)

    def test_old_flight_data_and_surprises(self):
        self.plan(flight("A1", "departure", MORNING + HOUR, passengers=100))
        self.at(MORNING, 90)
        self.assertEqual(self.forecast()["state"], "known")
        for at in range(MORNING + STEP, MORNING + AHEAD, STEP):
            self.at(at, 100)
        self.at(MORNING + AHEAD, 100)
        self.assertEqual(self.forecast()["state"], "known")
        self.at(MORNING + AHEAD + STEP, 300)
        self.assertEqual(self.forecast()["state"], "unsure")
        self.assertIn("unsure", self.run_aco("areas")[1])
        self.signals.move_clock(self.number, MORNING + 2 * HOUR)
        self.assertEqual(self.forecast(), {"state": "old", "values": []})
        self.assertIn("No forecast", self.run_aco("areas")[1])

    def test_accuracy_by_hand(self):
        self.plan(flight("A1", "departure", MORNING + DAY + 6 * HOUR, passengers=100))
        self.assertIsNone(self.people.accuracy(self.number, PIER))
        # Nobody is expected for some hours: the error is the count, and the first range is 50 people.
        for place, value in enumerate([0] * 6 + [10, 20, 60, 30]):
            self.at(MORNING + place * STEP, value)
        self.assertEqual(self.people.accuracy(self.number, PIER), {"count": 4, "error": 30, "inside": 75})
        for place in range(10, 6 + 270):
            self.at(MORNING + place * STEP, place % 10)
        found = self.forecast()
        self.assertFalse(found["assumed"])
        self.assertEqual(found["values"][0]["high"] - found["values"][0]["value"], 9)
        self.assertIn("mean error", self.run_aco("areas", PIER)[1])

    def test_forecasts_are_removed_after_their_period(self):
        self.plan(flight("A1", "departure", MORNING + HOUR))
        self.at(MORNING)
        self.signals.move_clock(self.number, MORNING + 31 * DAY)
        self.assertEqual(self.signals.expire(self.number)["forecast"], 1)


class Advice(Counted):
    def crowd(self):
        """2,000 passengers are in the pier from 80 to 95 minutes after the beginning."""
        self.plan(*(flight(f"A{place}", "departure", MORNING + 130 * 60, passengers=500) for place in range(4)),
                  flight("B1", "departure", MORNING + 130 * 60, gate="apt:gate:w01", passengers=500))

    def test_one_message_for_each_crowding(self):
        self.crowd()
        for minute in range(0, 180, 5):
            self.at(MORNING + minute * 60)
        advice, = self.incidents.crowding.list(self.number)
        at = {name: (int(times.parse(advice[name]).timestamp()) - MORNING) // 60 for name in ("since", "until", "expected")}
        # 75 minutes: 2000 * 75 / 80 = 1875 people. The last forecast above 1800 is for 95 minutes.
        self.assertEqual(at, {"since": 45, "expected": 75, "until": 110})
        self.assertEqual((advice["highest"], advice["limit"], len(advice["flights"]), len(advice["measures"])), (2000, 1800, 3, 4))
        self.assertEqual({item["gate"] for item in advice["flights"]}, {E01})
        for person, number in (("Li", 1), ("Wang", 1), ("Zhao", 1), ("Chen", 0)):
            found = [item for item in self.graph_area.people.messages(person) if item["text"][0] == "message.crowding"]
            self.assertEqual(len(found), number, person)
        self.assertEqual(self.incidents.list(self.number), [])

    def test_it_is_shown(self):
        self.crowd()
        self.at(MORNING + 45 * 60)
        for language, words in (("en", ("crowding expected", "Possible measure: Postpone maintenance work")), ("zh-CN", ("出现拥挤", "可采取的措施：将东指廊的维护作业"))):
            for command, number in ((("incidents",), 1), (("areas",), 1), (("areas", PIER), 2)):
                code, output, _ = self.run_aco(*command, "--lang", language)
                self.assertEqual(code, 0)
                for word in words[:number]:
                    self.assertIn(word, output)
        self.assertEqual(json.loads(self.run_aco("areas", PIER, "--json")[1])[0]["advice"]["highest"], 1875)
        self.assertEqual([self.problems(self.incidents.crowding.areas, self.number, name)[0][0] for name in ("apt:area:none", HALL)],
                         ["refused.unknown_resource", "refused.no_counter"])
        self.again()  # the next start of the program sends nothing again
        self.at(MORNING + 50 * 60)
        self.assertEqual(len(self.incidents.crowding.list(self.number)), 1)

    def test_maintenance_waits_for_the_crowd(self):
        """Maintenance that would begin during the crowd is told about, waits when people say so, and keeps its length."""
        self.crowd()
        unit, minute = "mec:air-handler:east-1", lambda value: MORNING + value * 60
        during = self.incidents.announce([unit], minute(80), minute(140), "Filter change", "Li")
        after = self.incidents.announce([unit], minute(150), minute(160), "Belt check", "Li")
        elsewhere = self.incidents.announce(["mec:air-handler:halls-1"], minute(80), minute(140), "Filter change", "Li")
        for value in range(0, 50, 5):
            self.at(minute(value))
        advice, = self.incidents.crowding.list(self.number)
        self.assertEqual(advice["overlaps"], [during])
        told = [item for item in self.graph_area.people.messages("Li") if item["text"][0] == "message.postpone"]
        self.assertEqual([item["text"][1]["number"] for item in told], [during])
        self.assertIn(f"maintenance --postpone {during}", self.run_aco("areas", PIER)[1])
        for number in (after, elsewhere):
            self.assertEqual(self.problems(self.incidents.postpone_maintenance, number, "Li")[0][0], "refused.no_crowd_overlap")
        code, output, _ = self.run_aco("maintenance", "--postpone", str(during))
        self.assertEqual(code, 0)
        self.assertIn("Postponed by Li: begins when East pier is no longer crowded", output)
        self.assertEqual(self.incidents.crowding.list(self.number)[0]["overlaps"], [])
        for value in range(50, 180, 5):
            self.at(minute(value))
        shown = self.incidents.maintenance()[0]
        self.assertEqual((shown["since"], shown["until"], shown["planned"], shown["waits_for"]),
                         (times.text(minute(110)), times.text(minute(170)), [times.text(minute(80)), times.text(minute(140))], None))
        self.assertIn("because of a crowd; announced for", self.run_aco("maintenance")[1])

    def test_scenarios(self):
        self.open()
        self.own_scenario("crowded-pier", "crowded-pier-delayed")
        since = {}
        for name in ("crowded-pier", "crowded-pier-delayed"):
            result = self.simulation.run(name)
            self.assertTrue(result["score"]["right"], result)
            run = result["run"]
            advice, = self.incidents.crowding.list(run)
            since[name] = times.parse(advice["since"]).timestamp() - self.signals.run(run)["started"]
            over = [item.at for item in self.signals.readings(run, COUNTER, "people", 0, 2**40) if item.value > 1800]
            self.assertGreater(over[0] - times.parse(advice["since"]).timestamp(), 600)
        self.assertGreater(since["crowded-pier-delayed"], since["crowded-pier"] + 1800)
        name = self.scenario("crowded-pier", more_flights=[], minutes=180)
        self.assertEqual(self.simulation.run(name)["score"]["checks"], [
            {"check": "incidents", "expected": 0, "found": 0, "right": True},
            {"check": "crowded", "expected": [PIER], "found": [], "right": False}])
        self.assertIn("areas with advice", self.run_aco("run", name)[1])


class WrongFiles(Airport):
    def test_they_are_refused(self):
        def wrong(name, edit, call=self.open):
            kept = (self.catalogue / f"{name}.json").read_bytes()
            self.change_file(name, edit)
            found = self.problems(call)
            (self.catalogue / f"{name}.json").write_bytes(kept)
            return found[0][1]["item"]

        self.assertEqual(wrong("flights", lambda content: content["stays"][1].update(area="apt:area:none")), "stays 2")
        self.assertEqual(wrong("flights", lambda content: content["stays"][0].update(enters=[5, 1])), "stays 1")
        self.assertEqual(wrong("flights", lambda content: content.pop("stays")), "stays")
        self.assertEqual(wrong("crowding", lambda content: content["measures"].pop("other")), "measures")
        self.assertEqual(wrong("crowding", lambda content: content.update(calm_minutes=-1)), "calm_minutes")
        self.assertEqual(wrong("types/people-counter", lambda content: content.update(only_counts=1)), "only_counts")
        self.assertEqual(wrong("metrics/people-counter", lambda content: content["queue"].update(only_with="x")), "queue.only_with")
        self.assertEqual(wrong("usual", lambda content: content["people-counter"]["metrics"]["people"].update(from_flights=1)),
                         "people-counter.people.from_flights")
        self.open()
        self.assertIsInstance(self.incidents, Incidents)
        self.own_scenario("crowded-pier")
        group = self.simulation.files.scenario("crowded-pier")["more_flights"][0]
        for item, changes in (("flights", {"flights": [], "more_flights": []}), ("more_flights", {"more_flights": [{**group, "count": 0}]}),
                              ("more_flights", {"more_flights": [{**group, "area": HALL}]}),
                              ("more_flights", {"more_flights": [{**group, "delay": {"minutes": 5}}]})):
            found = self.problems(self.simulation.files.scenario, self.scenario("crowded-pier", **changes))
            self.assertIn(item, [problem[1]["item"] for problem in found])
