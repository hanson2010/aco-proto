"""The cooling plant: a simple model of chillers, fans and areas, and what its readings say. All its values are assumptions."""
import math
from pathlib import Path

from ..pkg import times
from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, is_text, read_json

STEP, HOUR, DAY = 300, 3600, 86400
BAD = 2
VOLTS, POWER_FACTOR = 400, 0.9  # of a circuit with three phases
COMFORT = ("temperature", "humidity", "co2")
BEST_PART, USUAL_WATER, USUAL_OUTSIDE = 0.75, 7, 30  # corrected values are those under these conditions
NUMBERS = ("per_person_kw", "setpoint_c", "cop", "cop_per_water_k", "cop_per_outside_k", "part_loss", "cooling_per_water_k",
           "least_flow", "humidity.base", "humidity.per_water_k", "humidity.per_outside_k", "humidity.full_area",
           "co2.outside", "co2.full_area")
OF_AREA = ("cooling_kw", "base_kw", "outside_kw_per_k")


class Model:
    """Calculates the state that everything settles at. values: one part of cooling.json."""

    def __init__(self, values):
        self.values = values

    def energy_per_cooling(self, part, water, outside):
        """Electric power for each kW of cooling. part: share of the cooling capacity that is used."""
        values = self.values
        return 1 / (values["cop"] * (1 + values["cop_per_water_k"] * (water - USUAL_WATER))
                    * (1 - values["cop_per_outside_k"] * (outside - USUAL_OUTSIDE))
                    * (1 - values["part_loss"] * (part - BEST_PART) ** 2))

    def corrected(self, measured, part, water, outside):
        """What a chiller would need under usual conditions."""
        return measured * self.energy_per_cooling(BEST_PART, USUAL_WATER, USUAL_OUTSIDE) \
            / self.energy_per_cooling(part, water, outside)

    def capacity(self, cooling_kw, water):
        return cooling_kw * (1 + self.values["cooling_per_water_k"] * (water - USUAL_WATER))

    def area(self, name, people, limit, outside, water, more_kw=0):
        """Its fans move as much air as is needed. Only when that is not enough, it becomes warmer."""
        values, area = self.values, self.values["areas"][name]
        target = values["setpoint_c"]
        inside = area["base_kw"] + people * values["per_person_kw"] + more_kw
        need = max(0, inside + area["outside_kw_per_k"] * (outside - target))
        per_k = area["cooling_kw"] / (target + 1 - USUAL_WATER)  # for each K between the air and the water
        most = per_k * (target + 1 - water)
        flow, temperature = need / most, target
        if flow > 1:
            flow = 1
            temperature = (inside + area["outside_kw_per_k"] * outside + per_k * (water - 1)) / (area["outside_kw_per_k"] + per_k)
            need = per_k * (temperature + 1 - water)
        share = people / limit
        return {"temperature": temperature, "cooling_kw": need, "flow": flow,
                "humidity": values["humidity"]["base"] + values["humidity"]["per_water_k"] * (water - USUAL_WATER)
                + values["humidity"]["per_outside_k"] * (outside - USUAL_OUTSIDE) + values["humidity"]["full_area"] * share,
                "co2": values["co2"]["outside"] + values["co2"]["full_area"] * share}

    def plant(self, places, people, outside, water, chillers, more_kw=None):
        """places: area -> limit and fan_kw; people: area -> number; chillers: their cooling capacities, in order of use."""
        areas = {name: self.area(name, people[name], place["limit"], outside, water, (more_kw or {}).get(name, 0))
                 for name, place in places.items()}
        need, fans = sum(area["cooling_kw"] for area in areas.values()), 0
        for name, area in areas.items():
            area["fan_kw"] = places[name]["fan_kw"] * max(self.values["least_flow"], area["flow"]) ** 3
            fans += area["fan_kw"]
        used, able = 0, 0
        for capacity in chillers:
            if able >= need:
                break
            able, used = able + self.capacity(capacity, water), used + 1
        part = min(1, need / able) if able else 0
        each = self.energy_per_cooling(part, water, outside)
        return {"areas": areas, "cooling_kw": part * able, "chillers": used, "part": part, "energy_per_cooling": each,
                "chiller_kw": part * able * each, "fan_kw": fans, "energy_kw": part * able * each + fans}


def read_cooling(folder, areas):
    problems = []
    content = read_json(Path(folder) / "cooling.json", problems)
    if problems:
        raise Refused(*problems)

    def number(part, name):
        for step in name.split("."):
            part = part.get(step) if isinstance(part, dict) else None
        return is_number(part) and part >= 0

    def span(value):
        return isinstance(value, list) and len(value) == 2 and all(map(is_number, value)) and value[0] < value[1]

    def model(part):
        return (isinstance(part, dict) and all(number(part, name) for name in NUMBERS) and part["cop"] > 0
                and isinstance(part.get("areas"), dict) and part["areas"] and not set(part["areas"]) - set(areas)
                and all(number(area, name) and area[name] > 0 for area in part["areas"].values() for name in OF_AREA))

    content = content if isinstance(content, dict) else {}
    comfort, margin = content.get("comfort"), content.get("margin")
    checks = {**{name: is_text(content.get(name)) for name in ("source", "step", "undo_step")}, "model": model(content.get("model")),
              "simulated": model(content.get("simulated")),
              "interval_minutes": is_number(content.get("interval_minutes")) and 30 <= content["interval_minutes"] <= 60,
              "least_saving": is_number(content.get("least_saving")) and 0 < content["least_saving"] < 1,
              "occupied_from": number(content, "occupied_from"),
              "comfort": isinstance(comfort, dict) and set(comfort) == set(COMFORT) and all(map(span, comfort.values())),
              "margin": isinstance(margin, dict) and all(number(margin, name) for name in COMFORT)}
    if checks["model"] and checks["simulated"]:
        checks["simulated"] = set(content["model"]["areas"]) == set(content["simulated"]["areas"])
    wrong = [problem("refused.bad_type_file", file="cooling.json", item=item) for item, fits in checks.items() if not fits]
    if wrong:
        raise Refused(*wrong)
    return content


class Cooling:
    """readings: function (run, resource, metric, since, until); now: the present time of a run."""

    def __init__(self, folder, resources, passengers, readings, expected, now, paths):
        self.settings = read_cooling(folder, resources)
        self.model, self.simulated = Model(self.settings["model"]), Model(self.settings["simulated"])
        self.resources, self.passengers, self.readings, self.sends, self.now = resources, passengers, readings, expected, now
        working = [item for _, item in sorted(resources.items()) if item["status"] in (None, "in_service")]
        self.controller = next((item["id"] for item in working if item["fields"].get("controls_cooling")), None)
        self.chillers = [item["id"] for item in working if item["type"] == "chiller"]
        self.units = {area: [item["id"] for item in working if item["type"] == "air-handler" and item["location"] == area]
                      for area in self.settings["model"]["areas"]}
        self.places = {area: {"limit": resources[area]["fields"]["occupancy_limit"],
                              "fan_kw": sum(resources[unit]["fields"].get("rated_kw", 0) for unit in units)}
                       for area, units in self.units.items() if resources[area]["fields"].get("occupancy_limit")}
        self.measured = {item["id"]: self._loads(item["id"], paths) for item in working
                         if item["fields"].get("measures_load") and item["fields"].get("rated_a")}
        self.circuits = {circuit: loads for circuit, loads in self.measured.items() if loads}  # of the chillers: the model knows their load
        self.capacities = [resources[chiller]["fields"]["cooling_kw"] for chiller in self.chillers]

    # --- supply

    def _loads(self, circuit, paths):
        """Chiller -> rated power of its pumps and towers on the same circuit."""
        here = {other for other, path in paths.affected(circuit).items() if len(path) == 1}
        return {chiller: sum(self.resources[other]["fields"].get("rated_kw", 0)
                             for other in paths.direct_causes(chiller) & here) for chiller in self.chillers if chiller in here}

    def limit_kw(self, circuit):
        return math.sqrt(3) * VOLTS * POWER_FACTOR * self.resources[circuit]["fields"]["rated_a"] / 1000

    def share(self, circuit, running):
        """The load in % of the limit. running: chiller -> electric power; a pump and a tower run with each."""
        return 100 * sum(running[chiller] + more for chiller, more in self.circuits[circuit].items()
                         if chiller in running) / self.limit_kw(circuit)

    def _expected_share(self, circuit, water, outside, people):
        found = self.expected(water, outside, people)
        each = found["chiller_kw"] / found["chillers"] if found["chillers"] else 0
        return self.share(circuit, dict.fromkeys(self.chillers[:found["chillers"]], each))

    def loads(self, run, circuit):
        """Present load and that of the next 60 minutes, in % of the limit.

        People come from the flight plan, and the weather goes on changing as in the last hour. The model is scaled to the
        present load. There is no forecast with old data, and none for circuits without chillers.
        """
        now = self.now(run)
        if circuit not in self.circuits:
            return {"present": self.at(run, circuit, "load_share", now), "values": []}
        state = self.state(run)
        present, outside, setting = self.at(run, circuit, "load_share", now), state["outside"], state["setting"]
        moments = range(now // STEP * STEP, now // STEP * STEP + HOUR + 1, STEP)
        people = self.passengers.expected_people(run, moments, self.places)
        if people is None or None in (present, outside, setting):
            return {"present": present, "values": []}
        before = self.at(run, self.controller, "outside_temperature", now - HOUR)
        rise = 0 if before is None else (outside - before) / HOUR
        shares = {at: self._expected_share(circuit, setting, outside + rise * max(0, at - now), people[at]) for at in moments}
        first = shares[moments[0]]
        scale = present / first if first and present else 1
        return {"present": present, "values": [{"at": at, "share": round(shares[at] * scale, 1)} for at in moments[1:]]}

    def consumers(self, run, circuit):
        """What the circuit supplies and is not safety-critical, the largest present load first: (resource, kW)."""
        found = []
        for chiller in self.circuits[circuit]:
            power = self.at(run, chiller, "electric_power", self.now(run))
            if power and not self.resources[chiller]["safety_critical"]:
                found.append((chiller, round(power)))
        return sorted(found, key=lambda item: (-item[1], item[0]))

    def range(self):
        """The water temperatures that every chiller allows."""
        fields = [self.resources[chiller]["fields"] for chiller in self.chillers]
        return (max((item.get("lowest_water_temp_c", USUAL_WATER) for item in fields), default=USUAL_WATER),
                min((item.get("highest_water_temp_c", USUAL_WATER) for item in fields), default=USUAL_WATER))

    def part_of(self, run):
        """Whether the run has readings of the whole plant."""
        present = self.sends(run)
        return self.controller in present and all(item in present for item in (*self.chillers, *(
            unit for units in self.units.values() for unit in units)))

    # --- readings

    def at(self, run, resource, metric, at):
        """The newest good value at this time, or None."""
        found = [item.value for item in self.readings(run, resource, metric, at - 3 * STEP + 1, at) if item.quality != BAD]
        return found[-1] if found else None

    def _area(self, run, area, metric, at):
        values = [self.at(run, unit, metric, at) for unit in self.units[area] if self.resources[unit]["fields"].get("measures_area")]
        values = [value for value in values if value is not None]
        return sum(values) / len(values) if values else None

    def state(self, run, at=None):
        """Setting, weather, energy, and people and comfort of each area. What is not known is None."""
        at = self.now(run) if at is None else at
        present, areas = self.passengers.at(run, at), {}
        for area, place in self.places.items():
            people = present.get(area)
            areas[area] = {"people": people, "occupied": people is None or people > self.settings["occupied_from"],
                           **{name: self._area(run, area, name, at) for name in COMFORT}}
        powers = [self.at(run, resource, metric, at) for resource, metric in self._powers()]
        return {"setting": self.at(run, self.controller, "water_setting", at),
                "outside": self.at(run, self.controller, "outside_temperature", at), "areas": areas,
                "energy_kw": None if None in powers else sum(powers)}

    def course(self, run, since):
        """Every 5 minutes of a run, which began at since, for which all readings of energy are there: seconds since its start -> (kW, areas with
        people, those of them in their comfort range). Empty without a plant."""
        if not self.part_of(run):
            return {}
        until = self.now(run)
        moments = range(since + STEP, until + 1, STEP)

        def values(resource, metric):
            """The same as at() for all moments, with one look at the readings."""
            readings = [item for item in self.readings(run, resource, metric, since - 3 * STEP, until) if item.quality != BAD]
            found, place = [], 0
            for at in moments:
                while place < len(readings) and readings[place].at <= at:
                    place += 1
                last = readings[place - 1] if place else None
                found.append(last.value if last and last.at > at - 3 * STEP else None)
            return found

        powers = list(zip(*(values(*item) for item in self._powers())))
        comfort = {(area, name): [values(unit, name) for unit in self.units[area] if self.resources[unit]["fields"].get("measures_area")]
                   for area in self.places for name in COMFORT}
        found = {}
        for place, at in enumerate(moments):
            if None in powers[place]:
                continue
            present, used, kept = self.passengers.at(run, at), 0, 0
            for area in self.places:
                if (present.get(area) or 0) > self.settings["occupied_from"]:
                    known = {name: [own[place] for own in comfort[area, name] if own[place] is not None] for name in COMFORT}
                    used += 1
                    kept += not self.outside_range({name: sum(own) / len(own) if own else None for name, own in known.items()})
            found[at - since] = sum(powers[place]), used, kept
        return found

    def _powers(self):
        return [*((chiller, "electric_power") for chiller in self.chillers),
                *((unit, "fan_power") for units in self.units.values() for unit in units)]

    def outside_range(self, values, margin=False):
        """The comfort values that are not in their range: name -> how far, as a share of the range."""
        found = {}
        for name in COMFORT:
            (low, high), less = self.settings["comfort"][name], self.settings["margin"][name] if margin else 0
            if values[name] is not None:
                far = max(low + (less if low > 0 else 0) - values[name], values[name] - high + less)
                if far > 0:
                    found[name] = far / (high - low)
        return found

    # --- model

    def expected(self, water, outside, people):
        return self.model.plant(self.places, people, outside, water, self.capacities)

    def explained(self, run, at, water=None):
        """Energy that the model expects for a past time, with another water temperature if one is given, and the measured one."""
        state = self.state(run, at)
        people = {area: item["people"] for area, item in state["areas"].items()}
        if None in (state["energy_kw"], state["setting"], state["outside"], *people.values()):
            return None
        return self.expected(state["setting"] if water is None else water, state["outside"], people)["energy_kw"], state["energy_kw"]

    # --- chillers

    def corrected(self, run, events):
        """Readings of energy for each kW of cooling, without the influence of weather, water and load."""
        values, found = {}, []
        for event in events:
            if isinstance(event, dict) and event.get("kind") == "metric" and event.get("quality") == "good" \
                    and (event.get("resource") in self.chillers or event.get("resource") == self.controller):
                at = times.parse(event.get("at"))
                if at is not None and at.tzinfo is not None and is_number(event.get("value")):
                    values[event["resource"], event.get("metric"), math.floor(at.timestamp())] = event["value"]

        def value(resource, metric, at):
            return values[resource, metric, at] if (resource, metric, at) in values else self.at(run, resource, metric, at)

        for (chiller, metric, at), electric in values.items():
            if metric != "electric_power":
                continue
            cooling, water, outside = (value(*item, at) for item in (
                (chiller, "cooling_power"), (chiller, "water_temperature"), (self.controller, "outside_temperature")))
            if None in (cooling, water, outside) or cooling <= 0:
                continue
            part = cooling / self.model.capacity(self.resources[chiller]["fields"]["cooling_kw"], water)
            found.append((chiller, at, 1000 * self.model.corrected(electric / cooling, min(part, 1), water, outside)))
        return found

    def _mean(self, run, resource, metric, since, until):
        found = [item.value for item in self.readings(run, resource, metric, since + 1, until) if item.quality != BAD]
        return sum(found) / len(found) if len(found) >= DAY // STEP // 2 else None

    def _mean_people(self, run, since, until):
        found = [self.passengers.at(run, at) for at in range(since // STEP * STEP + STEP, until + 1, STEP)]
        return {area: None if any(item.get(area) is None for item in found) else sum(item[area] for item in found) / len(found)
                for area in self.places}

    def shares(self, run, chiller, started):
        """Why a chiller needs more energy than on the first day of the run: people, weather, itself and the rest, in kW."""
        now, found = self.now(run), []
        if now - started < 2 * DAY or chiller not in self.chillers or not self.part_of(run):
            return None
        for until in (started + DAY, now):
            since = until - DAY
            found.append({"electric": self._mean(run, chiller, "electric_power", since, until),
                          "own": self._mean(run, chiller, "energy_per_cooling", since, until),
                          "outside": self._mean(run, self.controller, "outside_temperature", since, until),
                          "all": [self._mean(run, other, "electric_power", since, until) for other in self.chillers],
                          "people": self._mean_people(run, since, until)})
        if any(None in (*item["all"], item["own"], item["outside"], *item["people"].values()) for item in found):
            return None
        first, last = found
        water = self.at(run, self.controller, "water_setting", now) or USUAL_WATER
        before, people, both = (self.expected(water, weather["outside"], there["people"])["chiller_kw"]
                                for weather, there in ((first, first), (first, last), (last, last)))
        part = last["electric"] / sum(last["all"])
        result = {"people": (people - before) * part, "weather": (both - people) * part,
                  "itself": last["electric"] * (1 - first["own"] / last["own"])}
        more = last["electric"] - first["electric"]
        return {"since": times.text(started), "more": round(more), **{name: round(value) for name, value in result.items()},
                "rest": round(more) - sum(round(value) for value in result.values())}
