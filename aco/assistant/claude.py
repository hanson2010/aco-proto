"""The Messages API of Claude."""
PATH, VERSION, MOST = "/v1/messages", "2026-10-21", 16000  # MOST: tokens of an answer, with the thinking before it


def request(settings, key, system, text, form):
    """Headers and body of one request."""
    asked = {"output_config": {"format": {"type": "json_schema", "schema": form}}} if settings["form"] == "schema" else {}
    return {"x-api-key": key or "", "anthropic-version": VERSION}, {
        "model": settings["model"], "max_tokens": MOST, "system": system,
        "messages": [{"role": "user", "content": text}], **asked}


def answer(body):
    """The text of an answer, or None if the model refused or stopped early."""
    if body.get("stop_reason") not in (None, "end_turn", "stop_sequence"):
        return None
    return "".join(block["text"] for block in body["content"] if block["type"] == "text")
