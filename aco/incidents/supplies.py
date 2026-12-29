"""Advice before a power circuit reaches its limit. Beyond the limit, its alert opens an incident."""
import json
from pathlib import Path

from ..pkg import times
from ..pkg.conditions import are_texts
from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, is_text, read_json
from .store import dump

OTHER, STEP, LIMIT = "other", 300, 100


class Supplies:
    def __init__(self, store, signals, people, folder):
        self.store, self.signals, self.people, self.cooling = store, signals, people, signals.cooling
        self.looked, problems = {}, []  # run -> time of the last look
        content = read_json(Path(folder) / "supplies.json", problems)
        if not problems:
            content = content if isinstance(content, dict) else {}
            warn, calm, measures = (content.get(name) for name in ("warn_share", "calm_minutes", "measures"))
            checks = {"source": is_text(content.get("source")), "warn_share": is_number(warn) and 0 < warn <= LIMIT,
                      "calm_minutes": is_number(calm) and calm >= 0,
                      "measures": isinstance(measures, dict) and OTHER in measures and all(map(are_texts, measures.values()))
                      and not set(measures) - {OTHER, *signals.resources}}
            problems = [problem("refused.bad_type_file", file="supplies.json", item=item)
                        for item, fits in checks.items() if not fits]
        if problems:
            raise Refused(*problems)
        self.settings = content

    def _sending(self, run, circuits):
        return [circuit for circuit in circuits if circuit in self.signals.expected(run)]

    def step(self, run, now):
        """Looks at the expected load every 5 minutes. People get one message for each advice."""
        if self.looked.get(run) == now // STEP:
            return
        self.looked[run] = now // STEP
        for circuit in self._sending(run, self.cooling.circuits):
            values = self.cooling.loads(run, circuit)["values"]
            if not values:
                continue
            over = [item for item in values if item["share"] > self.settings["warn_share"]]
            active = self.store.rows("SELECT * FROM incidents_supply WHERE run = ? AND resource = ? AND until IS NULL",
                                     run, circuit)
            highest = max((item["share"] for item in over), default=None)
            if over and active:
                self.store.update("supply", active[0]["number"], below=None, highest=max(highest, active[0]["highest"]))
            elif over:
                self._begin(run, circuit, now, over[0]["at"], highest)
            elif active:
                below = active[0]["below"] or now
                ended = now - below >= self.settings["calm_minutes"] * 60
                self.store.update("supply", active[0]["number"], below=below, until=now if ended else None)

    def _begin(self, run, circuit, now, expected, highest):
        number = self.store.add("supply", run=run, resource=circuit, since=now, expected=expected, highest=highest,
                                loads=dump(self.cooling.consumers(run, circuit)))
        names = [item["name"] for item in self.people.list() if item["role"] in ("user", "admin")]
        self.people.send(names, run, f"supply:{number}", now, ("message.supply", {
            "resources": [self.signals.resources[circuit]["name"]], "highest": highest}))

    def show(self, run):
        """Present and expected load of every circuit that sends its load, with its advice."""
        found = []
        for circuit in self._sending(run, self.cooling.measured):
            loads, rows = self.cooling.loads(run, circuit), self.list(run, circuit)
            highest = max(loads["values"], key=lambda item: item["share"], default=None)
            found.append({"resource": circuit, "present": loads["present"], "limit_kw": round(self.cooling.limit_kw(circuit)),
                          "highest": highest and {**highest, "at": times.text(highest["at"])},
                          "advice": next((row for row in rows if row["until"] is None), None),
                          "earlier": [row for row in rows if row["until"] is not None],
                          "forecast": circuit in self.cooling.circuits, "source": self.settings["source"]})
        return found

    def list(self, run, circuit=None):
        """Every advice of a run. One without an end still counts."""
        measures = self.settings["measures"]
        return [{"resource": row["resource"], "since": times.text(row["since"]), "until": times.text(row["until"]),
                 "expected": times.text(row["expected"]), "highest": row["highest"],
                 "loads": [{"resource": resource, "kw": kw} for resource, kw in json.loads(row["loads"])],
                 "measures": measures.get(row["resource"], measures[OTHER])}
                for row in self.store.rows("SELECT * FROM incidents_supply WHERE run = ?1 AND (?2 IS NULL OR resource = ?2)"
                                           " ORDER BY number", run, circuit)]
