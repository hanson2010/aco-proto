"""The figures of a report, all from stored results."""
import statistics

PARTS = {"business": ("effect", "cause", "response", "next"),  # flights and passengers first
         "technical": ("cause", "response", "effect", "next")}


def minutes(seconds):
    return None if seconds is None else round(seconds / 60, 1)


def figures(facts):
    """facts: for each incident its records, review, flights and actions. The result is the same for every view."""
    flights = {(flight["number"], flight["planned"]): flight for item in facts for flight in item["flights"]["flights"]}
    reviews = [item["review"] for item in facts]
    recovered = [item["response"]["recovered_s"] for item in reviews if item["response"]["recovered_s"] is not None]
    return {"incidents": len(facts),
            "flights": len(flights), "passengers": sum(item["passengers"] or 0 for item in flights.values()),
            "services": len({entry["resource"] for item in reviews for entry in item["impact"]["services"]}),
            "detected_minutes": minutes(statistics.median(item["response"]["detected_s"] for item in reviews)),
            "recovered_minutes": minutes(statistics.median(recovered)) if recovered else None,
            "resources": len({entry["resource"] for item in reviews for entry in item["impact"]["resources"]}),
            "alerts": sum(len(item["shown"]["alerts"]) for item in facts),
            "actions": sum(len(item["actions"]) for item in facts),
            "follow_ups": sum(len(item["follow_ups"]) for item in reviews)}
