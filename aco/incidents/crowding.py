"""Advice before an area becomes crowded. It is no incident, because nothing is broken.

Announced maintenance in a crowded area can wait: people postpone it, and it begins when the crowd has gone."""
import json
from pathlib import Path

from ..pkg import times
from ..pkg.conditions import are_texts
from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, read_json
from .store import dump

OTHER = "other"  # measures for areas without their own


class Crowding:
    def __init__(self, store, signals, people, folder):
        self.store, self.signals, self.people = store, signals, people
        problems = []
        content = read_json(Path(folder) / "crowding.json", problems)
        content = content if isinstance(content, dict) else {}
        calm, measures = content.get("calm_minutes"), content.get("measures")
        if not problems:
            if not is_number(calm) or calm < 0:
                problems.append(problem("refused.bad_type_file", file="crowding.json", item="calm_minutes"))
            if not (isinstance(measures, dict) and OTHER in measures and all(map(are_texts, measures.values()))
                    and not set(measures) - {OTHER, *signals.resources}):
                problems.append(problem("refused.bad_type_file", file="crowding.json", item="measures"))
        if problems:
            raise Refused(*problems)
        self.calm, self.measures = round(calm * 60), measures

    def _limit(self, area):
        return self.signals.resources[area]["fields"].get("occupancy_limit")

    def step(self, run, now):
        """Looks at every new forecast. People get one message for each crowding."""
        forecasts = self.signals.passengers.step(run)
        if forecasts is None:
            return
        present = self.signals.passengers.present(run)
        for area, forecast in forecasts.items():
            limit, count = self._limit(area), present[area].get("people")
            if limit is None:
                continue
            seen = [(item["at"], item["value"]) for item in forecast["values"]]
            seen = ([(now, count)] if count is not None else []) + seen
            over = [(at, value) for at, value in seen if value > limit]
            active = self.store.rows("SELECT * FROM incidents_crowding WHERE run = ? AND area = ? AND until IS NULL", run, area)
            if over:
                highest = round(max(value for _, value in over))
                if active:
                    self.store.update("crowding", active[0]["number"], below=None, highest=max(highest, active[0]["highest"]),
                                      ends=over[-1][0])
                else:
                    self._begin(run, area, now, over[0][0], over[-1][0], highest, limit)
                self._tell_overlaps(run, area, now)
            elif active and seen:
                below = active[0]["below"] or now
                ended = now - below >= self.calm
                self.store.update("crowding", active[0]["number"], below=below, until=now if ended else None)
                if ended:
                    self._release(active[0]["number"], now)

    def _begin(self, run, area, now, expected, ends, highest, limit):
        flights = self.signals.passengers.involved(run, area, expected)
        number = self.store.add("crowding", run=run, area=area, since=now, expected=expected, ends=ends, highest=highest,
                                most=limit, flights=dump(flights))
        self.people.send(self._told(), run, f"crowding:{number}", now, ("message.crowding", {
            "areas": [self.signals.resources[area]["name"]], "highest": highest, "limit": limit}))

    def _told(self):
        return [item["name"] for item in self.people.list() if item["role"] in ("user", "admin")]

    # --- maintenance that can wait for the crowd

    def _inside(self, resource, area):
        while resource is not None and resource != area:
            resource = (self.signals.resources.get(resource) or {}).get("location")
        return resource is not None

    def overlaps(self, advice, now):
        """Announced maintenance that has not begun, would begin before the crowd of an active advice has gone, and concerns
        something in its area."""
        end = (advice["ends"] or advice["expected"]) + self.calm
        return [row for row in self.store.rows(
            "SELECT * FROM incidents_maintenance WHERE ended_by IS NULL AND held IS NULL AND since > ? AND since < ?"
            " ORDER BY number", now, end) if any(self._inside(item, advice["area"]) for item in json.loads(row["resources"]))]

    def _tell_overlaps(self, run, area, now):
        """People get one message for each maintenance that a crowd overlaps."""
        advice, = self.store.rows("SELECT * FROM incidents_crowding WHERE run = ? AND area = ? AND until IS NULL", run, area)
        for row in self.overlaps(advice, now):
            self.people.send(self._told(), run, f"postpone:{advice['number']}:{row['number']}", now, ("message.postpone", {
                "number": row["number"], "areas": [self.signals.resources[area]["name"]],
                "resources": [self.signals.resources[item]["name"] for item in json.loads(row["resources"])]}))

    def postpone(self, number, person):
        """The maintenance waits until the crowd that overlaps it has gone. Returns the area of the crowd."""
        person = self.people.need(person, "work", "maintenance", number)
        for advice in self.store.rows("SELECT * FROM incidents_crowding WHERE until IS NULL ORDER BY number DESC"):
            if any(row["number"] == number for row in self.overlaps(advice, self.signals.run(advice["run"])["now"])):
                row, = self.store.rows("SELECT * FROM incidents_maintenance WHERE number = ?", number)
                self.store.update("maintenance", number, held=advice["number"], planned=dump([row["since"], row["until"]]),
                                  postponed_by=person)
                return advice["area"]
        raise Refused(problem("refused.no_crowd_overlap", number=str(number)))

    def _release(self, advice, now):
        """Maintenance that waited for a crowd begins now, as long as it was announced, or later as announced."""
        for row in self.store.rows("SELECT * FROM incidents_maintenance WHERE held = ?", advice):
            since, until = json.loads(row["planned"])
            begins = max(since, now)
            self.store.update("maintenance", row["number"], held=None, since=begins, until=begins + until - since)

    def areas(self, run, area=None):
        """Counts, forecast and present advice of every area with a counter, or everything about one of them."""
        people = self.signals.passengers
        present, forecasts = people.present(run), people.make(run)
        if area is not None and area not in present:
            raise Refused(problem("refused.unknown_resource" if area not in self.signals.resources else
                                  "refused.no_counter", id=area))
        found = []
        for name in [area] if area else sorted(present):
            values = present[name]
            item = {"area": name, "limit": self._limit(name), "counted": times.text(values.pop("at")), **values,
                    "forecast": {**forecasts[name], "values": [{**value, "at": times.text(value["at"])}
                                                               for value in forecasts[name]["values"]]},
                    "advice": next((row for row in self.list(run, name) if row["until"] is None), None)}
            if area:
                highest = max(forecasts[name]["values"], key=lambda value: value["value"], default=None)
                item |= {"flights": people.involved(run, name, highest["at"]) if highest else [],
                         "earlier": [row for row in self.list(run, name) if row["until"] is not None],
                         "accuracy": people.accuracy(run, name)}
            found.append(item)
        return found

    def list(self, run, area=None):
        """Every advice of a run. One without an end still counts."""
        now = self.signals.run(run)["now"]
        return [{"area": row["area"], "since": times.text(row["since"]), "until": times.text(row["until"]),
                 "expected": times.text(row["expected"]), "highest": row["highest"], "limit": row["most"],
                 "flights": json.loads(row["flights"]), "measures": self.measures.get(row["area"], self.measures[OTHER]),
                 "overlaps": [] if row["until"] else [item["number"] for item in self.overlaps(row, now)]}
                for row in self.store.rows("SELECT * FROM incidents_crowding WHERE run = ?1 AND (?2 IS NULL OR area = ?2)"
                                           " ORDER BY number", run, area)]
