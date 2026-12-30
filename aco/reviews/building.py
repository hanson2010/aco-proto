"""Builds the facts of a review from the records of the incident and its actions."""
from ..pkg import times

SHOWN_STEPS = ("proposed", "rehearsed", "rehearsal_failed", "approved", "rejected", "carried_out", "not_completed",
               "verified", "check_failed", "undone", "undo_failed", "not_recovered", "not_allowed", "expired",
               "outdated", "interrupted", "advised", "approved_once", "risk_risen", "withdrawn")
SHOWN_EVENTS = ("taken", "escalated", "reported", "again")


def seconds(text):
    return round(times.parse(text).timestamp())


def timeline(incident, actions, work_orders):
    """In order of time. Every entry names the record that it comes from."""
    found = []

    def add(at, kind, record, number, **detail):
        found.append({"at": at, "kind": kind, "record": record, "number": number, **detail})

    change = incident["trigger"]["change"]
    if change:
        add(change["at"], "change", "event", change["number"], resource=change["resource"], text=change["text"])
    first = min(incident["alerts"], key=lambda alert: (alert["raised"], alert["number"]))
    add(first["raised"], "first_alert", "alert", first["number"], resource=first["resource"], metric=first["metric"])
    add(incident["until"], "cause", "analysis", incident["analysis"], resource=incident["cause"],
        cause=incident["cause_kind"], score=incident["confidence"])
    if incident["confirmed"]:
        confirmed = incident["confirmed"]
        add(confirmed["at"], "cause_confirmed", "incident", incident["number"], resource=confirmed["cause"],
            cause=confirmed["kind"], person=confirmed["by"])
    for action in actions:
        for step in action["records"]:
            if step["kind"] in SHOWN_STEPS:
                add(step["at"], "action", "step", step["number"], action=action["number"], name=action["name"],
                    did=step["kind"], person=step["person"], reason=step["reason"])
    for order in work_orders:
        for place, change in enumerate(order["changes"]):
            add(change["at"], "work_order_changed" if place else "work_order", "work_order", order["number"], reason=change["reason"])
    closings = [item for item in incident["events"] if item["kind"] == "closed"]
    for item in incident["events"]:
        if item["kind"] in SHOWN_EVENTS or item in closings[:-1]:
            add(item["at"], item["kind"], "incident_event", item["number"], person=item["person"],
                **{name: item[name] for name in ("service", "text", "minutes") if name in item})
    add(incident["closed_at"], "closed", "incident", incident["number"], person=incident["closed_by"])
    order = ("change", "first_alert", "cause", "cause_confirmed", "again", "reported", "action", "taken", "escalated",
             "work_order", "work_order_changed", "closed")
    return sorted(found, key=lambda item: (item["at"], order.index(item["kind"]), item["number"]))


def response(incident, actions, started):
    """Seconds until the first alert and until the verified recovery. started: of the fault, if it is known."""
    began = seconds(incident["first"]) if started is None else started
    verified = [seconds(step["at"]) for action in actions for step in action["records"] if step["kind"] == "verified"]
    return {"start": times.text(began), "known": started is not None,
            "detected_s": min(seconds(alert["raised"]) for alert in incident["alerts"]) - began,
            "recovered_s": min(verified) - began if verified else None}


def impact(incident, paths, resources, is_service):
    """How long each resource was abnormal, and which airport services lie behind the nearest of them."""
    spans = {}
    for alert in incident["alerts"]:
        until = alert["back"] or alert["ended"] or incident["closed_at"]
        since, before = spans.get(alert["resource"], (alert["started"], until))
        spans[alert["resource"]] = min(since, alert["started"]), max(before, until)
    services = {}
    for resource in spans:
        for other, path in paths.affected(resource).items():
            if is_service(other):
                services.setdefault(other, []).append((len(path), resource))

    def entry(identifier, sources):
        since, until = min(spans[item][0] for item in sources), max(spans[item][1] for item in sources)
        return {"resource": identifier, "name": resources[identifier]["name"], "since": since, "until": until,
                "seconds": max(0, seconds(until) - seconds(since))}

    return {"resources": [entry(resource, [resource]) for resource in sorted(spans)],
            "services": [{**entry(service, nearest), "behind": nearest} for service, nearest in (
                (service, sorted(item for steps, item in found if steps == min(found)[0]))
                for service, found in sorted(services.items()))]}
