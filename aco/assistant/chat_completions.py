"""The format of OpenAI, which many services and local programs also use."""
PATH = "/chat/completions"


def request(settings, key, system, text, form):
    """Headers and body of one request."""
    asked = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": form}} \
        if settings["form"] == "schema" else {"type": "json_object"}
    return {"Authorization": f"Bearer {key}"} if key else {}, {
        "model": settings["model"], "response_format": asked,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}]}


def answer(body):
    """The text of an answer, or None if the model refused or stopped early."""
    choice = body["choices"][0]
    return choice["message"]["content"] if choice.get("finish_reason") in (None, "stop") else None
