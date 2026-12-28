"""The cause that the ranking and earlier incidents together point to. It helps a person to decide and never decides:
the ranking, its confidence and the risk of actions stay as they are."""

CAUTION = 2  # as many earlier incidents as this, with the same alerts, count as much as the ranking
ALIKE = 0.5  # a cause of the same type on another resource counts this much


def suggest(candidates, ruled_out, cases, checked=()):
    """candidates: as ranked; ruled_out: resources that were measured and normal; cases: earlier incidents with a known
    cause as {number, resource, share}, share: of the alerts in common; checked: ruled out on site. None when no cause is left."""
    def kind(resource):
        return resource.split(":")[1]

    ranked = [{"cause": item["resource"], "kind": item["kind"], "ranking": item["score"], "place": place}
              for place, item in enumerate(candidates, 1) if item["resource"] not in checked]
    names, types = {item["cause"] for item in ranked}, {kind(item["cause"]) for item in ranked}
    # A cause that people found earlier outside the ranking may be the right one again.
    for name in sorted({case["resource"] for case in cases} - names - {*ruled_out, *checked}):
        if kind(name) not in types:
            ranked.append({"cause": name, "kind": "degraded", "ranking": 0, "place": None})
            names.add(name)
    if not ranked:
        return None
    total = sum(case["share"] for case in cases)
    weight = total / (total + CAUTION)
    for item in ranked:
        item["same"] = [case["number"] for case in cases if case["resource"] == item["cause"]]
        item["alike"] = [case["number"] for case in cases if case["resource"] not in names and kind(case["resource"]) == kind(item["cause"])]
        support = sum(case["share"] * (1 if case["number"] in item["same"] else ALIKE) for case in cases
                      if case["number"] in item["same"] or case["number"] in item["alike"])
        item["score"] = round((1 - weight) * item["ranking"] + (weight * support / total if total else 0), 2)
    best = min(ranked, key=lambda item: (-item["score"], item["place"] or len(ranked) + 1, item["cause"]))
    return {**best, "cases": len(cases)}
