"""How urgent an incident is for the airport, with every rule that was used."""

LEVELS = ("P0", "P1", "P2", "P3")


def priority(services, resources, short, urgent, unsafe=False):
    """services: service -> (criticality, failing); resources: criticality and safety_critical of every alerting one;
    short: services whose allowance is used up or will not last; unsafe: a safety limit was passed."""
    highest = min(LEVELS.index(item["criticality"]) for item in resources)
    reasons = []
    for service, (criticality, failing) in services.items():
        level = LEVELS.index(criticality)
        result = level if failing else max(min(level + 1, 3), highest)
        reasons.append({"rule": "failing" if failing else "at_risk", "service": service, "level": criticality,
                        "gives": LEVELS[result]})
    if not reasons:
        reasons.append({"rule": "no_service", "level": LEVELS[highest], "gives": LEVELS[min(highest + 1, 3)]})
    reasons.sort(key=lambda item: (item["gives"], item["rule"] != "failing", item.get("service", "")))
    found = LEVELS.index(reasons[0]["gives"])
    used_up = sorted(set(services) & set(short))
    if used_up and found:
        found -= 1
        reasons.append({"rule": "allowance", "service": used_up[0], "gives": LEVELS[found]})
    if any(item["safety_critical"] for item in resources) and found > 1:
        found = 1
        reasons.append({"rule": "safety", "gives": LEVELS[found]})
    if unsafe and found:
        found = 0
        reasons.append({"rule": "safety_limit", "gives": LEVELS[found]})
    if urgent and found:
        found = 0
        reasons.append({"rule": "undo_failed", "gives": LEVELS[found]})
    return LEVELS[found], reasons
