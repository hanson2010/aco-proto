"""What an action may do. Each check returns the reason for a refusal, or None."""
from ..pkg.errors import problem


def tier(runbook, targets):
    """The tier of the runbook, raised by what it would act on. Nothing lowers it."""
    if any(target["safety_critical"] for target in targets):
        return "T3"
    if runbook["tier"] == "T1" and any(target["domain"] == "MEC" for target in targets):
        return "T2"
    return runbook["tier"]


def whole_group(targets, resources):
    """A tag whose resources of one type are all among the targets. One resource alone is no group."""
    for target in targets:
        for tag in resources[target]["tags"]:
            group = {item["id"] for item in resources.values()
                     if item["type"] == resources[target]["type"] and tag in item["tags"]
                     and item["status"] == "in_service"}
            if len(group) > 1 and group <= set(targets):
                return tag
    return None


def targets_fit(proposal, resources, blocked, covers):
    """Reasons that lie in the targets. covers: whether a resource is part of the running scenario."""
    number, content = str(proposal["number"]), proposal["content"]
    targets = content["targets"]
    if not content["do"]:
        return None
    if len(targets) > content["most_targets"]:
        return problem("refused.action_limit", number=number, count=len(targets), limit=content["most_targets"])
    group = whole_group(targets, resources)
    if group:
        return problem("refused.action_group", number=number, group=group)
    for target in targets:
        if not covers(target):
            return problem("refused.action_outside", number=number, id=target)
        if target in blocked:
            return problem("refused.action_blocked", number=number, id=target, action=str(blocked[target]))
    return None


def incident_fits(proposal, incident):
    number = str(proposal["number"])
    if incident["state"] != "open":
        return problem("refused.incident_" + incident["state"], number=str(incident["number"]))
    if not certain(incident):
        return problem("refused.action_cause", number=number, incident=str(incident["number"]))
    if cause(incident)[0] != proposal["content"]["cause"]:
        return problem("refused.action_outdated", number=number)
    return None


def certain(incident):
    return incident["confirmed"] is not None or incident["result"] == "likely"


def cause(incident):
    """Resource and kind: confirmed by a person, or ranked first."""
    if incident["confirmed"]:
        return incident["confirmed"]["cause"], incident["confirmed"]["kind"]
    return incident["cause"], incident["cause_kind"]
