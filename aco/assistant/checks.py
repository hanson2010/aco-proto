"""Checks an answer of the model: its form, and for each statement its sources, figures and names."""
import re

IDENTIFIER = re.compile(r"\b(?:it|mec|apt):[a-z-]+:[a-z0-9-]+")
NAMED = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[-_.:][A-Za-z0-9]+)*")  # CV-T3-003, fids-01, P1: their digits are no figures
NUMBERS = r"E\d+(?:\s*(?:[,，、/和与及]|and|or)\s*E\d+)*"  # of records
MENTIONED = re.compile(rf"\s*[(（\[]\s*{NUMBERS}\s*[)）\]]|^\s*{NUMBERS}\s*[:：]\s*|(?<![A-Za-z0-9-]){NUMBERS}(?![A-Za-z0-9-])")
FIGURE = re.compile(r"\d+(?::\d+)+|\d+(?:[.,]\d+)*")


def wrong(content, form, place="answer"):
    """Where the content does not have the form, or None. Only the parts of JSON Schema that ACO uses."""
    kinds = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int}
    if not isinstance(content, kinds[form["type"]]) or form["type"] == "integer" and isinstance(content, bool):
        return place
    if "enum" in form and content not in form["enum"]:
        return place
    if form["type"] == "object":
        if set(content) != set(form["properties"]):
            return place
        return next((found for name, part in form["properties"].items()
                     if (found := wrong(content[name], part, f"{place}.{name}"))), None)
    if form["type"] == "array":
        return next((found for number, item in enumerate(content, 1)
                     if (found := wrong(item, form["items"], f"{place}.{number}"))), None)
    return None


def _number(text):
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
        text = text.replace(",", "")
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def figures(text):
    """Every figure in a text, as (how it is written, value or None for a time of day, whether it is a share in %)."""
    text = NAMED.sub(lambda match: " " if re.search(r"\d", match[0]) else match[0], IDENTIFIER.sub(" ", text))
    return [(match[0], None if ":" in match[0] else _number(match[0]), text[match.end():].lstrip()[:1] in ("%", "％"))
            for match in FIGURE.finditer(text)]


def missing_figures(text, sources):
    """The figures of a text that are in none of its sources. A source may give more digits."""
    known = {value for source in sources for _, value, _ in figures(source) if value is not None}
    lost = []
    for written, value, share in figures(text):
        if value is None:
            if not any(re.search(rf"(?<!\d){re.escape(written)}", source) for source in sources):
                lost.append(written)
            continue
        digits = len(written.rsplit(".", 1)[1]) if "." in written else 0
        if not any(round(other * scale, digits) == value for other in known for scale in ((1, 100) if share else (1,))):
            lost.append(written)
    return lost


def judge(statement, records, names):
    """A statement with the reason why it is unsupported, or None. records: number -> record with its text.

    reason: source (unknown or none), empty (only queries without a result), name or figure, with what was wrong.
    """
    sources, reason, about = statement["sources"], None, []
    unknown = [item for item in sources if item not in records]
    if unknown or not sources:
        reason, about = "source", unknown
    elif all(records[item]["empty"] for item in sources):
        reason = "empty"
    elif strange := [item for item in IDENTIFIER.findall(statement["text"]) if item not in names]:
        reason, about = "name", strange
    elif lost := missing_figures(statement["text"], [records[item]["text"] for item in sources]):
        reason, about = "figure", lost
    return {"text": statement["text"], "sources": sources, "unsupported": reason, "about": about}


def readable(text, records, kind, name, comma):
    """A statement as people read it: the numbers of records become the kind of record, and identifiers become names.

    kind, name: functions that give the name of a kind of record and of a resource, or None."""
    def mentioned(match):
        numbers = re.findall(r"E\d+", match[0])
        if any(number not in records for number in numbers):
            return match[0]
        if re.search(r"[)）\]:：]\s*$", match[0]):
            return ""
        return comma.join(dict.fromkeys(kind(records[number]["kind"]) for number in numbers))
    return IDENTIFIER.sub(lambda match: name(match[0]) or match[0], MENTIONED.sub(mentioned, text)).strip()
