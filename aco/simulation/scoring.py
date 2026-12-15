"""Compares the incidents of a run with the expected answer, after the run has ended."""


def score(expected, incidents, shown, crowded=(), supplies=()):
    """incidents: the list of a run without merged ones; shown: the one with the expected cause, or else with the expected
    priority, or else the first, or None;
    crowded: the areas with advice; supplies: the circuits with advice."""
    checks = [{"check": "incidents", "expected": expected["incidents"], "found": len(incidents)}]
    if crowded or "crowded" in expected:
        checks.append({"check": "crowded", "expected": sorted(expected.get("crowded", [])), "found": list(crowded)})
    if supplies or "supplies" in expected:
        checks.append({"check": "supplies", "expected": sorted(expected.get("supplies", [])), "found": list(supplies)})
    if shown and expected["incidents"]:
        first = shown["candidates"][0]
        unknown = shown["result"] == "unknown"
        trigger = shown["trigger"]
        checks += [
            {"check": "cause", "expected": expected["cause"], "found": "unknown" if unknown else first["resource"]},
            {"check": "kind", "expected": expected["kind"], "found": "unknown" if unknown else first["kind"]},
            {"check": "trigger", "expected": expected["trigger"] or "none",
             "found": trigger["change"]["resource"] if trigger["change"] else trigger["state"]}]
        if "priority" in expected:
            checks.append({"check": "priority", "expected": expected["priority"], "found": shown["priority"]})
        # Only when descriptions were loaded, and not when an action ended the signs before a failure was known.
        if "failure" in expected and shown["failure"] and (shown["failure"]["fits"] or not shown["recovery"]):
            checks.append({"check": "failure", "expected": expected["failure"],
                           "found": next((item["failure"] for item in shown["failure"]["fits"]), "unknown")})
    for check in checks:
        check["right"] = check["expected"] == check["found"]
    if shown:
        stated = {(item["resource"], "kind", item["kind"]) for item in shown["candidates"]}
        stated |= {(item["resource"], "state", item["state"]) for item in shown["affected"]}
        for item in expected.get("not_allowed", []):
            for field in ("kind", "state"):
                if field in item and (item["resource"], field, item[field]) in stated:
                    checks.append({"check": "not_allowed", "resource": item["resource"], "expected": None,
                                   "found": item[field], "right": False})
    return {"right": all(check["right"] for check in checks), "checks": checks}
