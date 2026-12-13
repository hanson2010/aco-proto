"""When to step in for worn equipment: keep watching, inspect or repair."""
DAY = 86400
INSPECT_WITHIN = DAY  # after a warning of the learned method alone


def repair_advice(signals, settings, run, resource, now, alone, condition):
    """do: watch, inspect or repair, with its time and the expected cost of each way. alone: since when only the learned
    method warns, or None. condition: from the normal values.

    A repair is advised for the last known quiet time before the earliest expected failure, or at once without any.
    """
    if alone:
        return {"do": "inspect", "reason": "learned", "by": alone + INSPECT_WITHIN, "cost": None}
    if condition["no_estimate"] == "reached":
        return {"do": "repair", "reason": "reached", "at": now, "until": None, "free": False, "cost": None}
    if not condition["left"]:
        return {"do": "inspect", "reason": "too_little", "by": None, "cost": None}
    cost, earliest = settings["cost"], condition["left"]["earliest"]

    def total(at, repair):
        return round(repair + cost["unused_day"] * max(0, earliest - at) / DAY, 1)

    present = total(now, cost.get(signals.flight_load(run, now), cost["peak"]))  # an unknown load counts like a peak
    if earliest - now > settings["watch_days"] * DAY:
        return {"do": "watch", "reason": "far", "cost": {"now": present, "later": None, "failure": cost["failure"]}}
    minutes = settings["minutes"].get(resource.split(":")[1], settings["minutes"]["other"])
    found = signals.free_times(run, resource, round(minutes * 60), earliest)
    at, until, free = found[-1] if found else (now, None, False)
    return {"do": "repair", "reason": "quiet" if found else "no_quiet", "at": at, "until": until, "free": free,
            "cost": {"now": present, "later": total(at, cost["low"]) if found else None, "failure": cost["failure"]}}
