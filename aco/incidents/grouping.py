"""Puts alerts into incidents by time and by failure paths."""


def connected(paths, one, other):
    """One can affect the other, or both have a direct cause in common."""
    return (one == other or one in paths.causes(other) or other in paths.causes(one)
            or bool(paths.direct_causes(one) & paths.direct_causes(other)))


def group(store, paths, run, alerts, now, seconds, wearing=(), second=lambda incident, alert: False):
    """Returns the numbers of the incidents that changed.

    An alert also joins the incident in which its resource has another active alert.
    wearing: resources whose wear shows over days, so that their alerts join an open incident at any time.
    second: whether an alert shows a second cause beside that of an incident. It then opens its own, and the two are not
    joined by later alerts: these go where their resource already is, otherwise to the newer one.
    """
    changed = set()
    for alert in store.alerts_numbered(alerts):
        fitting = []
        for incident in store.open(run):
            known = store.alerts(incident["number"])
            others = {item["resource"] for item in known}
            near = abs(alert["started"] - incident["latest"]) <= seconds
            if near and any(connected(paths, alert["resource"], resource) for resource in others) \
                    or alert["resource"] in wearing and alert["resource"] in others \
                    or any(item["resource"] == alert["resource"] and item["ended"] is None for item in known):
                fitting.append(incident)
        apart, numbers = None, [incident["number"] for incident in fitting]
        pair = next((incident for incident in fitting if incident["beside"] in numbers), None)

        def has(incident):
            return any(item["resource"] == alert["resource"] for item in store.alerts(incident["number"]))

        if pair:
            fitting = [next((incident for incident in fitting if has(incident)), pair)]
        elif fitting and not has(fitting[0]) and second(fitting[0], alert):
            apart, fitting = fitting[0]["number"], []
        if fitting:
            target = fitting[0]
        else:
            number = store.add("incident", run=run, state="open", opened=now, first=alert["started"],
                               latest=alert["started"], beside=apart)
            target = store.incident(number)
        for other in fitting[1:]:  # the alert connects several incidents
            store.db.execute("UPDATE incidents_alert SET incident = ? WHERE incident = ?",
                             (target["number"], other["number"]))
            if other["analysis"] is None:  # it was opened only now, so nobody has seen it
                store.db.execute("DELETE FROM incidents_incident WHERE number = ?", (other["number"],))
            else:
                store.update("incident", other["number"], state="merged", merged_into=target["number"])
            changed.discard(other["number"])
        times = [alert["started"], *(item[name] for item in (target, *fitting[1:]) for name in ("first", "latest"))]
        store.update("incident", target["number"], first=min(times), latest=max(times))
        store.update("alert", alert["number"], incident=target["number"])
        changed.add(target["number"])
    return changed
