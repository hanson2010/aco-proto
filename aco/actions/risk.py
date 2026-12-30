"""How risky an action is under the conditions of one moment, with the value of each factor."""

LEVELS = ("low", "medium", "high")
# criticality of the most critical working service -> risk at low, normal and peak load
BASE = {"P3": (0, 0, 0), "P2": (0, 0, 1), "P1": (0, 1, 1), "P0": (1, 1, 2)}
LOADS = {"low": 0, "normal": 1, "peak": 2, "unknown": 2}  # an unknown load counts as a peak
APPROVALS = {"T1": (0, 1, 2), "T2": (1, 1, 2)}  # number of supervisors or admins for low, medium and high risk
SURE = 0.95


def evaluate(content, targets, services, failing, load, confirmed):
    """targets: resources; services: criticality of each service behind them; failing: those that fail already."""
    working = {service: level for service, level in services.items() if service not in failing} \
        if content.get("interrupts") else {}
    worst = min(working.values(), default=None)
    base = BASE[worst][LOADS[load]] if worst else 0
    weak = [name for name, true in (
        ("critical_target", any(item["criticality"] == "P0" for item in targets)),
        ("no_undo", content["undo"] is None), ("unsure", not confirmed and content["score"] < SURE)) if true]
    raised = len(weak) > 1 and base < 2
    return {"level": LEVELS[base + raised], "raised": raised, "factors": {
        "criticality": min(item["criticality"] for item in targets), "interrupts": sorted(working),
        "service_level": worst, "failing": sorted(failing), "load": load, "undo": content["undo"] is not None,
        "score": content["score"], "confirmed": confirmed}}


def approvals(tier, level):
    return APPROVALS[tier][LEVELS.index(level)] if tier in APPROVALS else 0


def rank(level):
    return LEVELS.index(level)
