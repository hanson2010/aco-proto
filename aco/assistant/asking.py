"""One use of the model: sends the records, runs the queries it asks for, and checks the form of its answer."""
import json
import re
import time

from ..pkg.errors import Refused, problem
from . import checks, forms


def sendable(text, settings, key, people):
    """What goes to an outside model names no people. The key never goes into a text. people: (name, role)."""
    if key and key in text:
        raise Refused(problem("refused.key_in_text"))
    if settings["outside"]:
        for name, role in sorted(people, key=lambda item: -len(item[0])):
            pattern = re.escape(name)
            text = re.sub(rf"\b{pattern}\b" if name.isascii() else pattern, role or "person", text)
    return text


def _text(task, reader, left, records, about, wrong):
    """The task, the question and the records."""
    asks = "need" in forms.FORMS[task]["properties"]
    order = forms.TASKS[task].replace("{reader}", forms.READERS.get(reader, ""))
    if asks:
        order += forms.NEEDED.replace("{left}", str(left)) if left else '\nLeave "need" empty.'
    # JSON without "<" cannot end the marks around the records.
    listed = json.dumps([item["shown"] for item in records.found.values()] if records else [],
                        ensure_ascii=False).replace("<", "\\u003c")
    return "\n".join(part for part in (
        f"Task: {order}", about and f"Question: {json.dumps(about, ensure_ascii=False)}",
        wrong and f"Your last answer did not have the form: {wrong}.", f"<records>{listed}</records>") if part)


def use(model, task, records, language, people, about=None, reader=None):
    """Returns state, answer, seconds and everything that was sent and received.

    state: answered, or late, failed or broken without an answer. A broken answer is asked for once more.
    """
    began, sent, received, tries, left, wrong = time.monotonic(), [], [], 2, model.settings["queries"], None
    rounds = forms.ROUNDS.get(task, 1)
    form = forms.FORMS[task]
    rules = forms.RULES.replace("{language}", language["name"]).replace("{form}", json.dumps(form))
    while True:
        text = sendable(_text(task, reader, left, records, about, wrong), model.settings, model.key, people)
        sent.append(text)
        state, answer = model.ask(rules, text, form)
        received.append(answer)
        wrong = checks.wrong(answer, form) if state == "answered" else answer if state == "broken" else None
        if wrong:
            state, tries = "broken", tries - 1
            if tries:
                continue
        elif state == "answered" and answer.get("need") and left:
            for asked in answer["need"][:left]:
                records.query(asked)
            rounds -= 1
            left = left - len(answer["need"][:left]) if rounds else 0
            continue
        return {"state": state, "answer": answer if state == "answered" else None,
                "seconds": round(time.monotonic() - began, 2), "input": sent, "output": received}
