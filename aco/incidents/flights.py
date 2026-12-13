"""Which flights an incident affects, and which ones it could affect."""
from ..pkg import times

AHEAD = 3 * 3600
UNSURE = ("declining", "missing")  # kinds of alerts that do not say that something failed


def affected(signals, paths, run, alerts, unavailable, closed, now):
    """unavailable: service -> [(since, until or None)]; closed: when the incident was closed, or None."""
    plan = signals.flights.plan(run)
    if not plan:
        return {"state": "none", "flights": [], "passengers": 0}
    end = closed or now + AHEAD
    spans = []  # (resources, since, until, state)
    for alert in alerts:
        reached = {alert["resource"], *paths.affected(alert["resource"])}
        failed = alert["kind"] not in UNSURE
        if failed:
            spans.append(({alert["resource"]}, alert["started"], min(alert["ended"] or end, end), "affected"))
        if closed is None and alert["ended"] is None:
            spans.append((reached, now, end, "at_risk"))
    for service, periods in unavailable.items():
        spans += [({service}, since, min(until or end, end), "affected") for since, until in periods if since < end]
    found = {}
    for hits, since, until, state in spans:
        for _, _, flight, need in signals.flights.used(run, hits, since, until):
            item = found.setdefault(flight["number"], {**signals.flights.shown(flight, now), "needs": set(),
                                                       "effect": "at_risk"})
            item["needs"].add(need)
            if state == "affected":
                item["effect"] = "affected"
    flights = sorted(({**item, "needs": sorted(item["needs"])} for item in found.values()),
                     key=lambda item: (item["expected"], item["number"]))
    return {"state": "old" if plan["old"] and closed is None else "known", "confirmed": times.text(plan["confirmed"]),
            "until": times.text(end), "flights": flights, "passengers": sum(item["passengers"] for item in flights)}
