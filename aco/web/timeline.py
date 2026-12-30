"""The way of an incident from the first event to the lesson: its steps, and everything that happened in the order of time."""

DONE, NOW, NONE, FAILED = "done", "now", "none", "failed"


def steps(words, found, actions, orders, review, records, waits, follow_ups, closable):
    """State, text and time of detection, cause, proposal, approval, action, check, review and follow-up.

    A step without a record stays in the list and is stated as missing. waits: how much the review still waits for (see
    the reviews); follow_ups: the work created from it, without what was withdrawn;
    closable: whether the incident can be closed now, or is."""
    t, action = words.t, actions[-1] if actions else None
    did = {record["kind"]: record for record in action["records"]} if action else {}
    none = NONE, t("web.step_none"), None
    closed = next((item for item in orders if item["state"] == "closed"), None)

    def record(state, *kinds):
        one = max((did[kind] for kind in kinds if kind in did), key=lambda item: item["number"], default=None)
        if one is None:
            return None
        text = t(f"action.did_{one['kind']}")
        return state, t("action.by", text=text, person=one["person"]) if one["person"] else text, one["at"]

    if found["confirmed"]:
        cause = DONE, t("web.cause_confirmed", person=found["confirmed"]["by"]), found["confirmed"]["at"]
    elif found["cause_kind"] == "alarm":
        cause = DONE, t("web.cause_alarm"), None
    else:
        cause = DONE if found["result"] == "likely" else NONE if found["state"] == "closed" else NOW, t(f"web.cause_{found['result']}"), None

    # only people do it: ACO gave advice, or there is only a work order for a known cause
    people = "advised" in did or not action and bool(orders) and cause[0] == DONE
    waiting = next((item for item in orders if item["state"] == "open"), None) if found["state"] == "open" and people else None

    proposal = (DONE, t.content(action["name"]), action["at"]) if action else \
        (DONE, t("web.step_order", number=orders[-1]["number"]), orders[-1]["created"]) if orders else none

    if people:
        approval = DONE, t("web.step_advice" if action else "web.step_no_approval"), None
    elif action and action["state"] in ("rehearsed", "approved_once", "risk_risen") and action["approvals_needed"]:
        approval = NOW, t("web.step_waiting", count=action["approvals_needed"] - len(action["approvals"])), None
    else:
        approval = record(FAILED, "rejected") or record(DONE, "approved", "approved_once") or \
            ((NONE, t("web.step_no_approval"), None) if "started" in did else none)

    carried = record(FAILED, "not_completed", "interrupted") or record(DONE, "carried_out", "started") or \
        ((NOW, t("web.step_order_open", number=waiting["number"]), None) if waiting else
         (DONE, t("web.step_people", person=closed["closed_by"]), closed["closed_at"]) if closed else none)
    if action and action["state"] == "carried_out":
        check = NOW, t("web.step_checking"), None
    elif people and closed and not waiting:  # people did it: the alerts say whether the readings are normal again
        abnormal = any(item["ended"] is None or item["ended"] == found["closed_at"] for item in found["alerts"])  # or ended only by closing
        check = (DONE, t("web.step_normal"), None) if not abnormal else (NOW, t("web.step_not_normal"), None) if not closable else \
            (NONE, t("web.step_never_normal"), None)
    else:
        check = record(FAILED, "undone", "undo_failed", "check_failed", "not_recovered") or record(DONE, "verified") or none

    if review and found["state"] == "closed":  # the review with its reference case; its work belongs to the next step
        kept = any(item["kind"] == "failure_mode" and item["state"] == "accepted" for item in records)
        reviewed = (NOW, t("web.waits_lessons", count=waits["lessons"]), None) if waits["lessons"] else \
            (DONE, t("web.step_case_kept" if kept else "web.step_reviewed"), None)
        owned = [item for item in follow_ups if item["owner"]]
        going = sum(item["state"] == "open" for item in owned)
        left = [text for count, text in ((waits["work"], t("web.waits_work", count=waits["work"])), (waits["no_owner"], t("web.waits_owner", count=waits["no_owner"])),
                                         (going, t("web.step_follow_open", count=going))) if count]
        lesson = (NOW, " · ".join(left), None) if left else \
            (DONE, t("web.step_follow_done", count=len(owned)) if owned else t("web.step_no_follow"), None)
    else:
        reviewed = (NOW, t("web.step_close_first"), None) if found["state"] == "open" and people and closed and not waiting and closable else none
        lesson = none
    return [{"state": state, "text": text, "at": at} for state, text, at in
            ((DONE, "", found["opened"]), cause, proposal, approval, carried, check, reviewed, lesson)]


def timeline(words, found, actions, orders, records, review):
    """Every entry with its time, group and text. `original` is a text as its system or a person wrote it."""
    t, entries = words.t, []

    def add(at, group, text, **more):
        entries.append({"at": at, "group": group, "text": text, **more})

    change = found["trigger"]["change"]
    if change:
        add(change["at"], "change", _pair(t, words.name(change['resource']), t.content(change['text'])))
    together = {}  # the alerts of one resource that began at the same time share a line
    for alert in found["alerts"]:
        together.setdefault((alert["resource"], alert["started"]), []).append(alert)
    for (resource, started), same in together.items():
        ended = None if any(item["ended"] is None for item in same) else max(item["ended"] for item in same)
        add(started, "alert", _pair(t, words.name(resource), t("web.also").join(_alert(words, item) for item in same)), ended=ended)
    for candidate in found["candidates"]:
        logs = {}
        for item in candidate["evidence"]:
            if item["kind"] == "log":
                logs.setdefault(str(item["text"]), []).append(item)
        for same in logs.values():
            add(same[0]["at"], "log", words.name(candidate["resource"]), original=t.content(same[0]["text"]), count=len(same))
    for item in found["events"]:
        if item["kind"] != "action":
            _event(words, add, item)
    if found["confirmed"]:
        about = found["confirmed"]
        add(about["at"], "incident", t("web.did_confirm", person=about["by"], cause=words.name(about["cause"]), kind=t(f"cause.{about['kind']}")))
    for action in actions:
        for record in action["records"]:
            text = t(f"action.did_{record['kind']}")
            if record["person"]:
                text = t("action.by", text=text, person=record["person"])
            if record["reason"]:
                text = t("action.because", text=text, reason=t(record["reason"][0], **record["reason"][1]))
            add(record["at"], "action", _pair(t, t.content(action['name']), text))
    for order in orders:
        for place, change in enumerate(order["changes"]):
            add(change["at"], "order", t("web.did_order_changed" if place else "web.did_order", number=order["number"],
                                         reason=t(change["reason"][0], **change["reason"][1])))
        if order["closed_at"]:
            add(order["closed_at"], "order", t("web.did_finish", number=order["number"], person=order["closed_by"]), original=order["note"])
    if review and found["closed_at"]:
        add(found["closed_at"], "review", t("web.did_review", count=len(records)))
    return sorted(entries, key=lambda item: item["at"])


def _pair(t, name, text):
    return t("web.pair", name=name, text=text)


def _alert(words, alert):
    """What an alert says, without the name of its resource."""
    t = words.t
    if alert["metric"] is None:
        return t("cause." + {"missing": "silent", "declining": "declining"}.get(alert["kind"], "alarm"))
    metric = words.metric(alert["resource"], alert["metric"])
    if alert["value"] is None:
        return t("web.with_range", text=metric, range=t("web.unusable"))
    value, side = words.amount(alert["resource"], alert["metric"], alert["value"]), "high" if alert["high"] is not None else "low"
    if alert[side] is None:
        return f"{metric} {value}"
    key = "usual" if alert["kind"] == "out_of_range" else "limit"
    usual = t(f"web.{key}_{side}", value=words.amount(alert["resource"], alert["metric"], alert[side]))
    return t("web.with_range", text=f"{metric} {value}", range=usual)


def _event(words, add, item):
    values, key, note = {"person": item["person"]}, item["kind"], None
    if key == "priority":
        values |= {"before": item["before"] or "–", "after": item["after"]}
    elif key == "escalated":
        return add(item["at"], "incident", words.escalated(item))
    elif key == "reported":
        values |= {"service": words.name(item["service"]), "text": ""}
        note = item["text"]
    elif key in ("check_sent", "ruled_out"):
        values["resource"] = words.name(item["resource"])
    elif key == "refused":
        values["name"] = item["runbook"]
    elif key == "closed" and item["person"]:
        key, note = "closed_by", item.get("note")
    add(item["at"], "incident", words.t(f"event.{key}", **values).rstrip(" :："), **({"original": note} if note else {}))
