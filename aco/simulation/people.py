"""Simulated people in the areas. They come from the flights, but not exactly as planned."""
from ..signals.service import people_inside

COME, COME_WIDTH = 0.95, 0.07  # share of the planned passengers who come
EARLY_S = 240  # how far the flow of a flight is usually shifted


class People:
    def __init__(self, plan, stays, resources, chance):
        self.stays, self.resources, self.chance, self.flights = stays, resources, chance, []
        self.longest = max((abs(minute) for stay in stays for minute in (*stay["enters"], *stay["leaves"])), default=0) * 60
        changes = {number: (at, value) for at, number, field, value in plan.changes if field == "expected"}
        for flight in plan.flights:
            random = chance(flight["planned"], flight["number"], "people")
            at, expected = changes.get(flight["number"], (None, flight["planned"]))
            shift = round(random.gauss(0, EARLY_S))
            self.flights.append({**flight, "planned": flight["planned"] + shift, "expected": expected + shift, "changed": at,
                                 "passengers": flight["passengers"] * max(0, random.gauss(COME, COME_WIDTH))})

    def number(self, area, at):
        return sum(flight["passengers"] * people_inside(self.stays, self.resources, flight, area, at)
                   for flight in self.flights if abs(flight["expected"] - at) <= 2 * self.longest)
