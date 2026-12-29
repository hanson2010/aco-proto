"""People in the areas: the estimate from the flights, for now and the next 30 minutes."""
from aco.pkg import times

from .support import DAY, HOUR, NOW, Airport
from .test_flights import E01, MORNING, flight

PIER, HALL = "apt:area:east-pier", "apt:area:departures-hall"


class Planned(Airport):
    """A run with flights that the test writes itself."""

    def setUp(self):
        super().setUp()
        self.open()
        self.number = self.signals.start_run(MORNING)
        self.people = self.signals.passengers

    def plan(self, *flights, confirmed=MORNING):
        self.signals.flights.set_plan(self.number, NOW, NOW + 2 * DAY, flights, confirmed)

    def present(self, area=PIER):
        return self.people.at(self.number, self.signals.run(self.number)["now"])[area]

    def values(self):
        return self.people.make(self.number)[PIER]


class Estimate(Planned):
    def test_old_flight_data_is_unknown_not_zero(self):
        self.assertEqual((self.people.at(self.number, MORNING), self.people.make(self.number)), ({}, {}))
        self.plan(flight("A1", "departure", MORNING + 45 * 60, passengers=120))
        self.assertEqual((self.present(), self.present(HALL)), (120, 0))
        self.signals.move_clock(self.number, MORNING + HOUR)
        self.assertEqual((self.present(), self.people.make(self.number)), (None, {}))
        self.assertEqual(self.people.at(self.number, MORNING)[PIER], 120)  # what was known then stays known

    def test_a_rejected_record_keeps_its_content(self):
        self.signals.take(self.number, [{"kind": "metric", "source": "a", "resource": "it:none:1", "metric": "x", "at": times.text(MORNING)}])
        self.assertEqual(self.signals.quarantine(self.number)[0]["content"]["metric"], "x")


class Forecast(Planned):
    def test_the_forecast_rises_before_the_people(self):
        """Passengers enter the pier from 130 to 50 minutes before their flight and leave it from 35 to 10."""
        self.plan(*(flight(f"A{place}", "departure", MORNING + 130 * 60, passengers=160) for place in range(4)))
        self.assertEqual(self.values(), [40, 80, 120, 160, 200, 240])
        self.assertEqual(self.present(), 0)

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

    def test_forecasts_of_earlier_versions_are_removed_after_their_period(self):
        self.signals.store.db.execute("INSERT INTO signals_forecast VALUES (?, ?, ?, 1, 0, 2)", (self.number, PIER, MORNING))
        self.signals.move_clock(self.number, MORNING + 31 * DAY)
        self.assertEqual(self.signals.expire(self.number)["forecast"], 1)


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
        self.open()
        group = self.simulation.files.scenario("flight-peak")["more_flights"][0]
        for item, changes in (("flights", {"flights": [], "more_flights": []}), ("more_flights", {"more_flights": [{**group, "count": 0}]}),
                              ("more_flights", {"more_flights": [{**group, "area": HALL}]}),
                              ("more_flights", {"more_flights": [{**group, "delay": {"minutes": 5}}]})):
            found = self.problems(self.simulation.files.scenario, self.scenario("flight-peak", **changes))
            self.assertIn(item, [problem[1]["item"] for problem in found])
