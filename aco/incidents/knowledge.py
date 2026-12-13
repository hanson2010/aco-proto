"""Keeps the descriptions of failures, what fitted each incident, and what people found on site."""
import json

from ..pkg import times
from ..pkg.errors import Refused, problem
from .failures import OTHER, compare, needed
from .signs import Signs
from .store import dump
from .wear import HOUR


class Knowledge:
    def __init__(self, store, signals, normals, settings):
        self.store, self.signs = store, Signs(signals, normals, settings)
        self.resources = signals.resources
        self._read()

    def _read(self):
        self.used = {row["name"]: (row["version"], json.loads(row["content"])) for row in self.store.rows(
            "SELECT * FROM incidents_failure WHERE in_use = 1 ORDER BY name")}

    # --- descriptions

    def load(self, found, person):
        """Replaces all descriptions in use. A changed one gets the next version. Returns their names by what is new."""
        result, now = {"new": [], "changed": [], "unchanged": [], "removed": sorted(set(self.used) - set(found))}, \
            times.stamp(times.utc_now())
        with self.store.change():
            self.store.db.execute("UPDATE incidents_failure SET in_use = 0")
            for name, content in sorted(found.items()):
                latest = self.store.rows("SELECT * FROM incidents_failure WHERE name = ? ORDER BY version DESC LIMIT 1", name)
                if latest and json.loads(latest[0]["content"]) == content:
                    self.store.db.execute("UPDATE incidents_failure SET in_use = 1 WHERE name = ? AND version = ?",
                                          (name, latest[0]["version"]))
                    result["unchanged"].append(name)
                    continue
                self.store.add("failure", name=name, version=latest[0]["version"] + 1 if latest else 1, in_use=1,
                               content=dump(content), person=person, loaded=now)
                result["changed" if latest else "new"].append(name)
        self._read()
        return result

    def version(self, name, version):
        return json.loads(self.store.rows("SELECT content FROM incidents_failure WHERE name = ? AND version = ?",
                                          name, version)[0]["content"])

    def _name(self, name):
        """From the newest version, whether it is in use or not."""
        return json.loads(self.store.rows("SELECT content FROM incidents_failure WHERE name = ? ORDER BY version DESC"
                                          " LIMIT 1", name)[0]["content"])["name"]

    def list(self):
        """Every description in use."""
        return [{**self._texts(content), **self._counted(name), "failure": name, "version": version}
                for name, (version, content) in self.used.items()]

    def show(self, name):
        """One description with its versions and findings."""
        versions = self.store.rows("SELECT * FROM incidents_failure WHERE name = ? ORDER BY version", name)
        if not versions:
            raise Refused(problem("refused.unknown_failure", name=name, known=", ".join(self.used) or "–"))
        return {**self._texts(json.loads(versions[-1]["content"])), **self._counted(name),
                "failure": name, "in_use": name in self.used, "version": versions[-1]["version"],
                "versions": [{"version": row["version"], "loaded": row["loaded"], "person": row["person"]}
                             for row in versions],
                "findings": [self._finding(row) for row in self.store.rows(
                    "SELECT * FROM incidents_finding WHERE found = ?1 OR suggested = ?1 ORDER BY number", name)]}

    @staticmethod
    def _texts(content):
        """The field failure of a file would hide the name of the description."""
        return {**content, "texts": {"part": content["part"], "function": content["function"],
                                     "failure_text": content["failure"], "mechanism": content["mechanism"]}}

    def names(self, kind):
        """What can be found on site on a resource of this type."""
        return [name for name, (_, content) in self.used.items() if kind in content["types"]] + list(OTHER)

    # --- experience

    def _latest_findings(self):
        """The last finding of each incident."""
        return self.store.rows("SELECT * FROM incidents_finding WHERE number IN"
                               " (SELECT max(number) FROM incidents_finding GROUP BY incident) ORDER BY number")

    @staticmethod
    def _judged(rows, name, signs=None):
        """How often the failure was right and wrong, for the same signs only if they are given."""
        right = wrong = 0
        for row in rows:
            listed = json.loads(row["signs"])
            if name in listed and (signs is None or sorted(listed[name]) == sorted(signs)):
                right += row["found"] == name
                wrong += row["suggested"] == name != row["found"]
        return right, wrong

    def _counted(self, name):
        return dict(zip(("right", "wrong"), self._judged(self._latest_findings(), name)))

    def of_model(self, incident, resource):
        """What was found in other incidents on resources of the same model, the most frequent first, or None."""
        def model(identifier):
            found = self.resources.get(identifier, {})
            return found.get("type"), (found.get("fields") or {}).get("model")

        if model(resource)[1] is None:
            return None
        found = {}
        for row in self._latest_findings():
            if row["incident"] != incident and model(row["resource"]) == model(resource):
                item = found.setdefault(row["found"], {"found": row["found"], "count": 0})
                item |= {"count": item["count"] + 1, "resource": row["resource"], "work_order": row["work_order"],
                         "at": times.text(row["at"]), "name": None if row["found"] in OTHER else self._name(row["found"])}
        return {"model": model(resource)[1], "findings": sorted(found.values(), key=lambda item: (-item["count"], item["found"]))}

    # --- comparing

    def look(self, incident, resource, now):
        """Compares at every new ranking and each hour, until somebody has found the failure on site."""
        known = {name: item for name, item in self.used.items() if resource.split(":")[1] in item[1]["types"]}
        last = self._last(incident["number"])
        if not known or last and (last["analysis"], last["resource"], last["at"] // HOUR) == (
                incident["analysis"], resource, now // HOUR) or self.finding(incident["number"]):
            return
        metrics = sorted(set().union(*(needed(content) for _, content in known.values())))
        same = last is not None and last["resource"] == resource
        seen = {sign["metric"] for group in json.loads(last["content"]).values() for item in group
                for sign in item["for"] if sign["state"] == "slowly"} if same else ()
        states = {name: self.signs.of(incident["run"], resource, name, now, name in seen) for name in metrics}
        if same and all(state["state"] == "missing" for state in states.values()):
            return  # nothing new is known
        rows = [row for row in self._latest_findings() if row["incident"] != incident["number"]]
        fits, ruled_out = compare(known, states, lambda name, signs: self._judged(rows, name, signs))
        content = {"fits": fits, "ruled_out": ruled_out}
        values = {"analysis": incident["analysis"], "at": now, "content": dump(content)}
        if same and _outline(json.loads(last["content"])) == _outline(content):
            self.store.update("match", last["number"], **values)
        else:
            self.store.add("match", incident=incident["number"], resource=resource, **values)

    def _last(self, incident):
        found = self.store.rows("SELECT * FROM incidents_match WHERE incident = ? ORDER BY number DESC LIMIT 1", incident)
        return found[0] if found else None

    def match(self, incident):
        """What fitted last, with the texts of the versions that were used, or None when nothing was compared."""
        last = self._last(incident)
        if last is None:
            return None
        content = json.loads(last["content"])
        for item in content["fits"] + content["ruled_out"]:
            described = self.version(item["failure"], item["version"])
            item |= {name: described[name] for name in ("name", "part", "source", "steps")}
            item["checks"] = [{"metric": metric, "text": described["checks"][metric]} for metric in item["missing"]]
            for sign in item["against"]:
                if "unlike" in sign:
                    sign["unlike_name"] = self._name(sign["unlike"])
        return {"resource": last["resource"], "at": times.text(last["at"]), **content}

    # --- findings

    def finding(self, incident):
        found = self.store.rows("SELECT * FROM incidents_finding WHERE incident = ? ORDER BY number DESC LIMIT 1", incident)
        return self._finding(found[0]) if found else None

    def _finding(self, row):
        return {**{name: row[name] for name in ("incident", "work_order", "resource", "suggested", "version", "found",
                                                "note", "person")},
                "name": None if row["found"] in OTHER else self._name(row["found"]), "at": times.text(row["at"]),
                "right": row["suggested"] and row["suggested"] == row["found"]}

    def found(self, incident, resource, found, work_order, note, person, now):
        match = self._last(incident)
        fits = json.loads(match["content"])["fits"] if match and match["resource"] == resource else []
        self.store.add("finding", incident=incident, work_order=work_order, resource=resource, found=found,
                       suggested=fits[0]["failure"] if fits else None, version=fits[0]["version"] if fits else None,
                       signs=dump({item["failure"]: [sign["metric"] for sign in item["for"]] for item in fits}),
                       note=note, person=person, at=now, recorded=times.stamp(times.utc_now()))


def _outline(content):
    """Everything but the values of the metrics, which change all the time."""
    return [[{**item, **{part: [{name: value for name, value in sign.items() if name not in ("value", "normal")}
                                for sign in item[part]] for part in ("for", "against")}}
             for item in content[group]] for group in ("fits", "ruled_out")]
