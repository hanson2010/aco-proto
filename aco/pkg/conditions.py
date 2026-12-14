"""Conditions and texts that runbooks and preventive rules have in common."""
from .files import is_text

KINDS = ("degraded", "overloaded", "failed", "silent", "not_measured", "declining", "alarm", "reported")  # of a cause
TRIGGERS = ("setting", "change", "none")


def wrong(when, types):
    """The parts of a condition that are not valid."""
    if not isinstance(when, dict):
        return ["when"]
    found = [f"when.{name}" for name in sorted(set(when) - {"types", "kinds", "trigger"})]
    for name, known in (("types", types), ("kinds", KINDS)):
        value = when.get(name, [])
        if not isinstance(value, list) or not all(isinstance(item, str) and item in known for item in value):
            found.append(f"when.{name}")
    if when.get("trigger", "none") not in TRIGGERS:
        found.append("when.trigger")
    return found


def fits(when, kind_of_resource, kind_of_cause, change):
    """change: the possible triggering change, or None."""
    trigger = when.get("trigger")
    return (kind_of_resource in when.get("types", [kind_of_resource])
            and kind_of_cause in when.get("kinds", [kind_of_cause])
            and (trigger is None or trigger == "none" and change is None
                 or trigger == "change" and change is not None
                 or trigger == "setting" and change is not None and "setting" in change))


def are_texts(value):
    return isinstance(value, list) and bool(value) and all(is_text(item) for item in value)


def fill(text, values):
    """Puts values into {name}. Text and values may be plain or have one text for each language."""
    def one(text, language):
        for name, value in values.items():
            if isinstance(value, dict):
                value = value.get(language) or next(iter(value.values()))
            text = text.replace("{" + name + "}", str(value))
        return text

    if isinstance(text, dict):
        return {language: one(item, language) for language, item in text.items()}
    return one(text, "en")
