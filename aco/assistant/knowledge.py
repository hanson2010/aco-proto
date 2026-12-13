"""The passages that can answer a question: documents, failure descriptions, runbooks and closed incidents."""
import re

PLACE = re.compile(r"{\w+}")  # where the steps of a runbook name the equipment


def _joined(value):
    """Every text in a value, in all its languages."""
    if isinstance(value, dict):
        return " ".join(_joined(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return " ".join(map(_joined, value))
    return value if isinstance(value, str) else ""


def passage(kind, title, section, text, role="viewer", outside=True, document=None, more=""):
    """title and text: plain or for each language. more: further words by which it can be found."""
    return {"kind": kind, "title": _joined(title), "named": title, "section": section, "text": text, "role": role,
            "outside": outside, "document": document, "words": " ".join((_joined(title), _joined(section), _joined(text), more))}


def both(*texts):
    """Several texts as one for each language."""
    tags = sorted({tag for text in texts if isinstance(text, dict) for tag in text}) or ["en"]
    return {tag: "\n".join((text.get(tag) or next(iter(text.values()), "")) if isinstance(text, dict) else str(text)
                           for text in texts if text) for tag in tags}


def of_documents(documents):
    for item in documents:
        details = {name: item[name] for name in ("name", "version", "date", "owner", "language")}
        for section, text in item["sections"]:
            yield passage("document", item["title"], section, text, item["role"], item["outside"], details)


def of_failures(failures):
    names = {item["failure"]: item["name"] for item in failures}
    for item in failures:
        more = item["failure"].replace("-", " ")
        yield passage("failure", item["name"], "", both(item["texts"]["failure_text"], item["texts"]["mechanism"]), more=more)
        yield passage("failure", item["name"], "", both(*item["steps"]), more=more)
        for other in item.get("unlike", ()):
            check = item["checks"].get(other["metric"])
            if check and other["failure"] in names:  # what tells the two apart
                yield passage("failure", {tag: f"{name} / {names[other['failure']].get(tag, '')}" for tag, name in
                                          item["name"].items()}, "", check, more=more)


def of_runbooks(runbooks):
    for name, item in runbooks.items():
        steps = [{tag: PLACE.sub("…", text) for tag, text in step.items()} if isinstance(step, dict) else PLACE.sub("…", step)
                 for step in item.get("steps") or [step["step"] for step in item.get("order", ())]]
        yield passage("runbook", item["name"], "", both(*steps), more=name.replace("-", " "))


def of_incidents(incidents, resources, words):
    """incidents: closed ones with cause, change, finding and lessons; words(kind): the name of a cause for each language."""
    for item in incidents:
        texts = [resources[item["cause"]]["name"], words(item["kind"]), item["change"], item["found"], item["note"], *item["lessons"]]
        title = {tag: f"{name} {item['incident']}" for tag, name in words("incident").items()}
        yield passage("closed", title, "", both(*[text for text in texts if text]), more=item["cause"])
