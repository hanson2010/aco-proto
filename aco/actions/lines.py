"""Changing a whole line of equipment: whether a standby is ready, and what the change means for the baggage."""
import statistics

from ..pkg.errors import problem

HOUR = 3600


def ready_standby(graph, incidents, run, target):
    """(the only standby that can be used now, None), or (None, the reason why there is none)."""
    ready = [other for other, status in graph.standbys(target).items() if status == "standby"]
    if len(ready) != 1:
        return None, problem("work_order.standby_none", id=target)
    replacing = incidents.replacing(run)
    for part in graph.parts(ready[0]):
        if part in replacing:
            return None, problem("work_order.standby_used", id=ready[0])
        if incidents.state(run, part) != "normal":
            return None, problem("work_order.standby_alert", id=ready[0], part=part)
    return ready[0], None


def describe(graph, signals, runbook, line, standby, run, now):
    """What the proposal shows of the change. The number of delayed bags is an estimate from the last hour."""
    parts, others = graph.parts(line), graph.parts(standby)
    supplied = set(graph.fed(others))
    lost = {item["id"] for source in graph.fed(parts) if source not in supplied
            for item in graph.impact(source)["resources"] if item["id"].split(":")[1] in runbook.get("loses", ())}
    delay, delayed = runbook.get("delay"), None
    if delay:
        loads = [item.value for part in parts
                 for item in signals.readings(run, part, delay["per_minute"], now - HOUR, now) if item.quality != 2]
        delayed = round(statistics.fmean(loads) * delay["seconds"] / 60) if loads else None
    return {"parts": parts, "standby_parts": others, "loses": sorted(lost), "delayed": delayed,
            "delay_s": delay and delay["seconds"], "alone": [other for other in graph.replaces(standby) if other != line]}
