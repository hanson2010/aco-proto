"""The simulated cooling plant. It follows the same idea as ACO's model, but with other values."""
import math

DAY, SETTLES = 86400, 600  # seconds in which the water comes most of the way to a new setting
NOISE = {"electric_power": 0.01, "cooling_power": 0.01, "fan_power": 0.02, "humidity": 0.01, "co2": 0.01,
         "temperature": 0.004, "outside_temperature": 0.005, "load_share": 0.005, "water_temperature": 0.01}
OPEN_DOORS = ((300, 1), (600, 0.5), (900, 0.15))  # seconds after doors opened, and the part of the warm air still there


class CoolingPlant:
    def __init__(self, plant, cooling):
        """plant: the simulated airport with people, weather, doors and faults."""
        self.plant, self.cooling, self.model = plant, cooling, cooling.simulated
        self.weather = plant.scenario["weather"]
        self.settings = [(-math.inf, plant.scenario["water_setting"])]
        self.known = {}  # the state at the latest times

    def knows(self, resource):
        """All that it cools with. The load of other circuits does not follow from the cooling."""
        return resource not in self.cooling.measured or resource in self.cooling.circuits

    def change(self, at, setting):
        self.settings.append((at, setting))
        self.known.clear()

    def setting(self, at):
        return [value for since, value in self.settings if since <= at][-1]

    def water(self, at):
        level = self.settings[0][1]
        for (since, value), (until, _) in zip(self.settings[1:], [*self.settings[2:], (at, None)]):
            if since <= at:
                level = value + (level - value) * math.exp(-(min(until, at) - since) / SETTLES)
        return level

    def outside(self, at):
        """Warmest at 15:00. The first day also counts for the time before the run."""
        days, day = self.weather.get("days", [0]), max(0, (at - self.plant.start) // DAY)
        hour = (at + 8 * 3600) % DAY / 3600
        return self.weather["mean"] + days[min(day, len(days) - 1)] + self.weather["swing"] * math.sin(math.pi * (hour - 9) / 12)

    def people(self, area, at):
        """Before the run, every day is like its first one, because there is no flight plan."""
        while at < self.plant.start:
            at += DAY
        return self.plant.people.number(area, at) if self.plant.people else 0

    def _doors(self, area, at):
        return next(((item, at - since) for item in self.plant.scenario["doors"]
                     for since in [self.plant.start + item["at_minute"] * 60]
                     if item["area"] == area and since <= at < since + item["minutes"] * 60), (None, 0))

    def state(self, at):
        if at not in self.known:
            if len(self.known) > 20:
                self.known.clear()
            running = [chiller for chiller in self.cooling.chillers if not self.plant.value(chiller, "stopped", at)]
            people = {area: self.people(area, at) for area in self.cooling.places}
            more = {area: (self._doors(area, at)[0] or {}).get("more_kw", 0) for area in people}
            found = self.model.plant(self.cooling.places, people, self.outside(at), self.water(at), [
                self.cooling.resources[chiller]["fields"]["cooling_kw"] for chiller in running], more)
            self.known[at] = {**found, "running": running[:found["chillers"]]}
        return self.known[at]

    def value(self, resource, metric, at):
        value = self._exact(resource, metric, at)
        return round(value * (1 + NOISE.get(metric, 0) * max(-3, min(3, self.plant.chance(at, resource, metric).gauss(0, 1)))), 2)

    def _exact(self, resource, metric, at):
        if metric == "water_setting":
            return self.setting(at)
        if metric == "outside_temperature":
            return self.outside(at)
        if metric == "water_temperature":
            return self.water(at)
        state = self.state(at)
        if metric in ("electric_power", "cooling_power"):
            if resource not in state["running"]:
                return 0
            cooling = state["cooling_kw"] * self.cooling.resources[resource]["fields"]["cooling_kw"] / sum(
                self.cooling.resources[chiller]["fields"]["cooling_kw"] for chiller in state["running"])
            return cooling if metric == "cooling_power" else \
                cooling * state["energy_per_cooling"] * (1 + self.plant.risen(resource, "energy_share", at))
        if metric == "load_share":
            return self.cooling.share(resource, {chiller: self._exact(chiller, "electric_power", at)
                                                 for chiller in state["running"]})
        area = self.cooling.resources[resource]["location"]
        found = state["areas"][area]
        if metric == "fan_power":
            return found["fan_kw"] * self.cooling.resources[resource]["fields"]["rated_kw"] / self.cooling.places[area]["fan_kw"]
        if metric == "temperature":
            doors, since = self._doors(area, at)
            return found["temperature"] + (next((part for until, part in OPEN_DOORS if since < until), 0) * doors["warmer_k"] if doors else 0)
        return found[metric]
