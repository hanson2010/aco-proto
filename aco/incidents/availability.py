"""How available the measured services are, and how much downtime they have left in their period."""
import math
from pathlib import Path

from ..pkg import times
from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, read_json
from .ranges import BAD

MINUTE, DAY = 60, 86400
FIELDS = {"measured_by", "share", "target", "period_days"}


def read_targets(catalogue, types):
    """Service -> target in percent, period in days, and what measures it."""
    path, problems = Path(catalogue) / "targets.json", []
    content = read_json(path, problems)
    if problems:
        raise Refused(*problems)

    def percent(value):
        return is_number(value) and 0 < value < 100

    def days(value):
        return isinstance(value, int) and not isinstance(value, bool) and value > 0

    if not isinstance(content, dict) or not isinstance(content.get("services"), dict):
        raise Refused(problem("refused.bad_type_file", file=path.name, item="services"))
    start = times.parse(content.get("period_start"))
    wrong = [item for item, right in (
        ("target", percent(content.get("target"))), ("period_days", days(content.get("period_days"))),
        ("period_start", start is not None),
        ("metrics", isinstance(content.get("metrics"), list) and bool(content["metrics"]))) if not right]
    for service, given in content["services"].items():
        kind = service.split(":")[1:2]
        share = given.get("share") if isinstance(given, dict) else None
        if not (isinstance(given, dict) and set(given) <= FIELDS and kind and types.get(kind[0], {}).get("airport_service")
                and ("share" in given) != ("measured_by" in given) and percent(given.get("target", 99))
                and days(given.get("period_days", 1))
                and (isinstance(share, dict) and set(share) == {"resource", "good", "all"} if "share" in given
                     else isinstance(given["measured_by"], list) and bool(given["measured_by"]))):
            wrong.append(service)
    if wrong:
        raise Refused(*(problem("refused.bad_type_file", file=path.name, item=item) for item in wrong))
    common = {"target": content["target"], "period_days": content["period_days"]}
    return {"start": start, "metrics": content["metrics"],
            "services": {service: {**common, **given} for service, given in content["services"].items()}}


def whole(value):
    """Rounded, and without a decimal point when nothing follows it."""
    value = round(value, 2)
    return int(value) if value == int(value) else value


class Availability:
    def __init__(self, store, signals, targets, zone):
        self.store, self.signals, self.metrics = store, signals, targets["metrics"]
        self.begin_of_periods = int(targets["start"].replace(tzinfo=targets["start"].tzinfo or zone).timestamp())
        self.services = {service: given for service, given in targets["services"].items()
                         if service in signals.resources}
        self.missing = sorted(set(targets["services"]) - set(self.services))
        self.judged = {}

    # --- measuring

    def _series(self, run, resource, since, until):
        """For each metric that says whether a service works: whether each reading is beyond its limit.

        since None: only the newest readings.
        """
        for name in self.metrics:
            metric = self.signals.known.get(resource, {}).get(name)
            if metric is not None:
                found = [item for item in self.signals.readings(run, resource, name,
                                                                    until - 3 * metric.interval if since is None else since,
                                                                    until, 2**62)
                         if item.quality != BAD]
                beyond = [metric.limit is not None and (item.value < metric.limit if metric.abnormal == "low"
                                                        else item.value > metric.limit) for item in found]
                yield beyond

    def failing(self, run, service, now):
        """The last two readings of a measuring resource were beyond its limit."""
        given = self.services.get(service, {})
        for resource in given.get("measured_by", ()):
            for beyond in self._series(run, resource, None, now):
                if len(beyond) > 1 and all(beyond[-2:]):
                    return True
        return False

    def _minute(self, run, service, since):
        """unavailable, when half of the readings of one metric are beyond the limit.

        A resource without any of these metrics, such as a switch, only has to send something.
        """
        silent = False
        for resource in self.services[service]["measured_by"]:
            series = [beyond for beyond in self._series(run, resource, since, since + MINUTE - 1) if beyond]
            if any(2 * sum(beyond) >= len(beyond) for beyond in series):
                return "unavailable"
            known = self.signals.known.get(resource, {})
            if known and not any(name in known for name in self.metrics):
                series = any(self.signals.readings(run, resource, name, since, since + MINUTE - 1, 2**62) for name in known)
            silent |= not series
        return "unknown" if silent else "available"

    def begin(self, run, used_before):
        """used_before: service -> minutes that were used in this period before the run."""
        for service, minutes in used_before.items():
            start = self.period(service, self.signals.run(run)["started"])[0]
            self.store.add("availability", run=run, service=service, state="before", since=start,
                           until=start + round(minutes * MINUTE))

    def judge(self, run, now):
        """Judges every minute that ended at least a minute ago. Returns whether there was one."""
        until = now // MINUTE * MINUTE - MINUTE
        if self.judged.get(run, 0) >= until:
            return False
        self.judged[run] = until
        started = -(-self.signals.run(run)["started"] // MINUTE) * MINUTE
        for service, given in self.services.items():
            if "measured_by" not in given:
                continue
            last = self.store.rows("SELECT * FROM incidents_availability WHERE run = ? AND service = ?"
                                   " AND state <> 'before' ORDER BY since DESC LIMIT 1", run, service)
            since, state, number = (last[0]["until"], last[0]["state"], last[0]["number"]) if last else (started, None, None)
            while since + MINUTE <= until:
                found = self._minute(run, service, since)
                if found == state:
                    self.store.update("availability", number, until=since + MINUTE)
                else:
                    number = self.store.add("availability", run=run, service=service, state=found, since=since,
                                            until=since + MINUTE)
                    state = found
                since += MINUTE
        return True

    # --- reading

    def period(self, service, at):
        length = self.services[service]["period_days"] * DAY
        start = self.begin_of_periods + (at - self.begin_of_periods) // length * length
        return start, start + length

    def unavailable(self, run, service):
        return [(row["since"], row["until"]) for row in self.store.rows(
            "SELECT since, until FROM incidents_availability WHERE run = ? AND service = ? AND state = 'unavailable'"
            " ORDER BY since", run, service)]

    def summary(self, run, service):
        given, now = self.services[service], self.signals.run(run)["now"]
        start, end = self.period(service, now)
        result = {"service": service, "name": self.signals.resources[service]["name"], "target": given["target"],
                  "period_start": times.text(start), "period_end": times.text(end)}
        if "share" in given:
            return {**result, **self._share(run, given, start, now)}
        minutes = {row["state"]: whole(row["seconds"] / MINUTE) for row in self.store.rows(
            "SELECT state, sum(until - since) AS seconds FROM incidents_availability WHERE run = ? AND service = ?"
            " AND since >= ? GROUP BY state", run, service, start)}
        allowance = whole((end - start) / MINUTE * (100 - given["target"]) / 100)
        used = whole(minutes.get("unavailable", 0) + minutes.get("before", 0))
        runs_out = None
        if used > 0:
            runs_out = start + math.floor(max(now - start, DAY) * allowance / used)
        return {**result, "allowance": allowance, "used": used, "used_before": minutes.get("before", 0),
                "unknown": minutes.get("unknown", 0), "measured": minutes.get("available", 0) + minutes.get("unavailable", 0),
                "remaining": whole(max(0, allowance - used)), "missed": used >= allowance,
                "runs_out": times.text(runs_out) if used < allowance and runs_out and runs_out < end else None}

    def _share(self, run, given, start, now):
        """The share of good results, such as bags that were sorted correctly."""
        share = given["share"]
        good, every = (sum(item.value for item in self.signals.readings(run, share["resource"], share[name], start, now)
                           if item.quality != BAD) for name in ("good", "all"))
        value = 100 * good / every if every else None
        # Rounded towards the failure, so that a missed target never looks as if it was met.
        return {"share": None if value is None else math.floor(value * 100) / 100,
                "missed": value is not None and value < given["target"], "runs_out": None}

    def short(self, run):
        """Services whose allowance is used up or will not last."""
        found = set()
        for service, given in self.services.items():
            if "measured_by" in given:
                summary = self.summary(run, service)
                if summary["missed"] or summary["runs_out"]:
                    found.add(service)
        return found

