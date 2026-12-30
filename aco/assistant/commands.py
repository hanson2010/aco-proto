"""Commands of the assistant area."""
import contextlib
import sqlite3
import tempfile
from pathlib import Path

from ..actions.service import Actions
from ..collection.service import Collection
from ..graph.service import Graph
from ..incidents.service import Incidents
from ..pkg import cli
from ..pkg.errors import Refused, problem
from ..pkg.words import Words
from ..reviews.service import Reviews
from ..signals.service import Signals
from ..simulation.service import Simulation
from .service import PARTS, Assistant

LONGEST = 160  # characters of a source in a list


def add_commands(commands, common, t):
    def command(name, run, number=None):
        added = cli.add_command(commands, common, t, name, lambda options, screen: _with_assistant(run, options, screen))
        if number:
            added.add_argument("number", metavar="NUMBER", type=int, help=t(f"help.{number}"))
        return added

    switch = command("assistant", assistant).add_mutually_exclusive_group()
    switch.add_argument("--on", action="store_true", help=t("help.assistant_on"))
    switch.add_argument("--off", action="store_true", help=t("help.assistant_off"))
    command("load-documents", load_documents).add_argument("folder", metavar="FOLDER", type=Path, help=t("help.documents_folder"))
    asks = command("ask", ask)
    asks.add_argument("question", metavar="QUESTION", help=t("help.ask_question"))
    asks.add_argument("--incident", metavar="NUMBER", type=int, help=t("help.ask_incident"))
    asks.add_argument("--resource", metavar="ID", help=t("help.ask_resource"))
    asks.add_argument("--run", metavar="NUMBER", type=int, help=t("help.run_number"), dest="run_number")
    asks.add_argument("--after", metavar="NUMBER", type=int, help=t("help.ask_after"))
    command("explain", explain, "incident_number")
    command("suggest", suggest, "incident_number")
    command("lessons", lessons).add_argument("--since", metavar="DATE", required=True, help=t("help.closed_since"))
    report = command("draft-report", draft_report)
    about = report.add_mutually_exclusive_group(required=True)
    about.add_argument("number", metavar="NUMBER", type=int, nargs="?", help=t("help.incident_number"))
    about.add_argument("--since", metavar="DATE", help=t("help.closed_since"))
    report.add_argument("--view", choices=tuple(PARTS), default="business", help=t("help.incident_view"))
    command("answers", answers).add_argument("number", metavar="NUMBER", type=int, nargs="?", help=t("help.use_number"))
    judge_it = command("judge", judge, "use_number").add_mutually_exclusive_group(required=True)
    judge_it.add_argument("--right", action="store_true", help=t("help.judge_right"))
    judge_it.add_argument("--wrong", action="store_true", help=t("help.judge_wrong"))
    shown = command("drafts", drafts)
    shown.add_argument("number", metavar="NUMBER", type=int, nargs="?", help=t("help.draft_number"))
    shown.add_argument("--export", metavar="FILE", type=Path, help=t("help.draft_export"))
    accepts = command("accept-draft", accept_draft, "draft_number")
    accepts.add_argument("--owner", metavar="NAME", help=t("help.follow_up_owner"))
    accepts.add_argument("--due", metavar="DATE", help=t("help.follow_up_due"))
    command("decline-draft", decline_draft, "draft_number").add_argument(
        "--reason", metavar="TEXT", required=True, help=t("help.decline_reason"))
    compares = command("measure", measure)
    compares.add_argument("scenarios", metavar="SCENARIO", nargs="*", help=t("help.measure_scenarios"))
    compares.add_argument("--start", action="store_true", help=t("help.measure_start"))


@contextlib.contextmanager
def _opened(database, catalogue):
    place = database, catalogue
    with (Graph(*place) as graph, Signals(*place, graph) as signals, Incidents(*place, graph, signals) as incidents,
          Actions(*place, graph, signals, incidents) as actions, Collection(*place, graph, signals) as collection,
          Simulation(*place, graph, signals, incidents, actions, collection) as simulation,
          Reviews(*place, graph, signals, incidents, actions, simulation) as reviews,
          Assistant(*place, graph, signals, incidents, actions, simulation, reviews) as found):
        yield found


def _with_assistant(run, options, screen):
    with _opened(options.db, options.catalogue) as found:
        screen.zone = found.graph.zone
        run(found, options, screen)


def _language(screen):
    return {"tag": screen.t.tag, "name": screen.t.language.meta["name"]}


# --- settings and documents

def assistant(area, options, screen):
    if options.on or options.off:
        area.switch(options.on, options.by)
    found, t = area.shown(), screen.t
    if screen.as_json:
        screen.data(found)
        return
    screen.text(f"assistant.state_{found['state']}")
    if found["base_url"]:
        screen.text("assistant.model", model=found["model"], address=found["base_url"], format=found["format"])
        screen.text("assistant.outside" if found["outside"] else "assistant.inside")
        screen.text("assistant.key" if found["key"] else "assistant.no_key")
        screen.text("assistant.by_itself" if found["by_itself"] else "assistant.only_asked", count=found["by_itself"])
    screen.text("assistant.uses", count=found["uses"], right=found["right"], wrong=found["wrong"])
    if found["sent"]:
        screen.text("assistant.sent", kinds=", ".join(t(f"assistant.{kind}") for kind in found["sent"]))
    for item in found["documents"]:
        screen.text("assistant.document_line", **{name: item[name] for name in ("title", "version", "date", "owner", "role")},
                    outside=t("assistant.may_go" if item["outside"] else "assistant.stays"))
    if not found["documents"]:
        screen.text("assistant.no_documents")


def load_documents(area, options, screen):
    found = area.load_documents(options.folder, options.by)
    if screen.as_json:
        screen.data(found)
    else:
        screen.text("assistant.loaded", new=len(found["new"]), unchanged=len(found["unchanged"]))


# --- answers

def _words(area, screen):
    words = Words(area.signals, screen)
    words.readable = lambda text, records: area.readable(text, records, screen.t)
    return words


def _source(words, item):
    """One line about a record, or about a passage."""
    t, about = words.t, item["about"]
    values = {"kind": t(f"assistant.{item['kind']}")}
    text = ""
    if isinstance(about, dict) and "named" in about:
        text = _passage(t, about)
    elif isinstance(about, dict) and "metric" in about:
        text = f"{words.metric(item['resource'], about['metric'])} {words.amount(item['resource'], about['metric'], about['value'])}"
    elif isinstance(about, dict) and "incident" in about:
        text = f"{t('assistant.incident')} {about['incident']}"
    elif about:
        text = t.content(about)
    elif item["empty"]:
        asked = item["data"]["asked"]
        text = t("assistant.query_empty" if item["data"]["result"].startswith("nothing") else "assistant.query_failed",
                 query=t(f"assistant.query_{asked['query']}"), subject=asked["resource"] or asked["words"])
    if item["at"]:
        text = f"{t.format(words.time(item['at']))} {text}"
    if item["resource"]:
        text = f"{words.name(item['resource'])} {text}"
    text = " ".join(text.split())
    return t("assistant.source", **values, text=text if len(text) <= LONGEST else text[:LONGEST] + "…")


def _passage(t, item):
    title = t.content(item["named"]) + (f", {item['section']}" if item["section"] else "")
    if item["document"]:
        title = t("assistant.passage_of", title=title, **{name: item["document"][name] for name in ("version", "date", "owner")})
    return f"{title}: {t.content(item['text'])}"


def _statements(words, statements, records):
    """Each statement with its sources, or with the reason why it is unsupported."""
    for item in statements:
        yield 0, f"- {words.readable(item['text'], records)}"
        if item["unsupported"]:
            yield 1, words.t(f"assistant.unsupported_{item['unsupported']}", about=", ".join(item["about"]))
        for number in item["sources"]:
            if number in records:
                yield 1, _source(words, records[number])


def _shown(area, screen, use):
    """(level, text) of every line about one use."""
    t, words = screen.t, _words(area, screen)
    if use["state"] != "answered" and use["task"] != "ask":
        yield 0, t(f"assistant.no_answer_{use['state']}")
        return
    result = use["result"]
    yield from {"explain": _explained, "ask": _answered, "suggest": _suggested, "lessons": _learned,
                "report": _reported, "words": _wordings}[use["task"]](area, words, use, result or {})
    if use["state"] == "answered" and use["number"] and result:
        yield 0, t("assistant.judge", number=use["number"])


def _explained(area, words, use, result):
    t, records = words.t, use["records"]
    yield 0, t("assistant.only_suggests", model=use["model"])
    if result["dropped"]:
        yield 0, t(f"assistant.dropped_{result['dropped']}", cause=result["cause"])
    elif result["cause"] == "unknown":
        yield 0, t("assistant.cause_unknown")
    else:
        yield 0, t("assistant.cause", cause=words.resource(result["cause"]), kind=t(f"cause.{result['kind']}"))
    if result["first"]:
        yield 0, t("assistant.same" if result["cause"] == result["first"] else "assistant.first", cause=words.resource(result["first"]),
                   score=result["confidence"])
    if result["needs_person"]:
        yield 0, t("assistant.needs_person", number=use["subject"])
    for name in ("supports", "against"):
        if result[name]:
            yield 0, t(f"assistant.{name}")
            yield from _statements(words, result[name], records)
    for name in ("missing",):
        if result[name]:
            yield 0, t(f"assistant.{name}")
            yield from ((1, f"- {words.readable(item, records)}") for item in result[name])
    if result["separating_check"]:
        yield 0, t("assistant.separating_check", text=words.readable(result["separating_check"], records))


def _wordings(area, words, use, result):
    yield 0, words.t("assistant.wordings", words=", ".join([*result.get("english", ()), *result.get("chinese", ())]) or "–")


def _answered(area, words, use, result):
    t = words.t
    if use["state"] != "answered":
        yield 0, t(f"assistant.no_answer_{use['state']}")
    for title in result.get("not_sent", ()):
        yield 0, t("assistant.not_sent", title=title)
    statements = result.get("statements")
    if statements:
        yield 0, t("assistant.only_suggests", model=use["model"])
        yield from _statements(words, statements, use["records"])
        return
    if result.get("held_back"):
        yield 0, t("assistant.held_back")
    elif not result.get("passages") or statements is not None:
        yield 0, t("assistant.nothing_found")
    if result.get("passages") and statements is None:
        yield 0, t("assistant.passages")
        yield from ((1, "- " + " ".join(_passage(t, item).split())) for item in result["passages"])


def _suggested(area, words, use, result):
    t = words.t
    yield 0, t("assistant.only_suggests", model=use["model"])
    if result["runbook"] and (result["name"] or result["targets"]):
        yield 0, t("assistant.runbook_line", name=t.content(result["name"] or result["runbook"]), runbook=result["runbook"],
                   targets=", ".join(words.resource(item) if item in area.signals.resources else item for item in result["targets"]))
    if result["reasons"]:
        yield 0, t("assistant.reasons")
        yield from _statements(words, result["reasons"], use["records"])
    if result["refused"]:
        key, values = result["refused"]
        yield 0, t("assistant.not_used", reason=t(key, **values))
    elif result["draft"]:
        yield 0, t("assistant.drafted", number=result["draft"])
    elif result.get("exists"):
        yield 0, t("assistant.exists")
    elif result["runbook"]:
        yield 0, t("assistant.requested")
    else:
        yield 0, t("assistant.no_suggestion")


def _learned(area, words, use, result):
    t = words.t
    yield 0, t("assistant.only_suggests", model=use["model"])
    for number in result["drafts"]:
        yield from _draft(area, words, area.draft(number))
    for item in result["dropped"]:
        yield 0, t("assistant.lesson_dropped", text=t.content(item["text"]), reason=t(f"assistant.because_{item['reason']}"))
    if not result["drafts"] and not result["dropped"]:
        yield 0, t("assistant.no_pattern")


def _reported(area, words, use, result):
    t = words.t
    if result["differences"]:
        yield 0, t("assistant.report_refused")
        yield from _statements(words, result["differences"], use["records"])
    elif result["draft"]:
        yield from _draft(area, words, area.draft(result["draft"]))
    else:
        yield 0, t("assistant.no_report")
    if result["left_out"]:
        yield 0, t("assistant.left_out", count=result["left_out"])


def _show(area, screen, use):
    if screen.as_json:
        screen.data({name: value for name, value in use.items() if name not in ("input", "output")})
        return
    for level, line in _shown(area, screen, use):
        screen.line(line, level)


def ask(area, options, screen):
    _show(area, screen, area.ask(options.question, options.by, _language(screen), incident=options.incident,
                                resource=options.resource, run=options.run_number, after=options.after))


def explain(area, options, screen):
    _show(area, screen, area.explain(options.number, options.by, _language(screen)))


def suggest(area, options, screen):
    _show(area, screen, area.suggest(options.number, options.by, _language(screen)))


def lessons(area, options, screen):
    _show(area, screen, area.lessons(options.since, options.by, _language(screen)))


def draft_report(area, options, screen):
    _show(area, screen, area.report(options.by, _language(screen), options.view, options.number, options.since))


def answers(area, options, screen):
    if options.number:
        _show(area, screen, area.answer(options.number))
        return
    found = area.answers()
    if screen.as_json:
        screen.data(found)
        return
    for item in found:
        screen.text("assistant.use_line", number=item["number"], time=screen.time(item["at"]), person=item["person"],
                    task=screen.t(f"assistant.task_{item['task']}"), subject=item["subject"] or "–", model=item["model"],
                    state=screen.t(f"assistant.use_{item['judged'] or item['state']}"))
    if not found:
        screen.text("assistant.no_uses")


def judge(area, options, screen):
    area.judge(options.number, options.right, options.by)
    if screen.as_json:
        screen.data({"use": options.number, "judged": "right" if options.right else "wrong"})
    else:
        screen.text("assistant.judged", number=options.number)


# --- drafts

def _draft(area, words, item):
    """(level, text) of every line of a draft."""
    t, content = words.t, item["content"]
    yield 0, t("assistant.report_line", number=item["number"]) if item["kind"] == "report" else \
        t("assistant.draft_line", number=item["number"], kind=t(f"assistant.draft_{item['kind']}"), state=t(f"review.record_state_{item['state']}"))
    if item["reason"]:
        yield 1, t("assistant.declined_because", reason=item["reason"])
    if item["kind"] == "runbook":
        yield 1, t("assistant.draft_runbook_text", name=t.content(content["runbook"]["name"]), file=content["name"],
                   number=content["incident"])
        steps = content["runbook"].get("steps") or [step["step"] for step in content["runbook"].get("order", ())]
        yield from ((2, f"- {t.content(step)}") for step in steps)
    elif item["kind"] == "lesson":
        yield 1, t("assistant.draft_lesson_text", kind=t(f"prevention.{content['kind']}"), text=t.content(content["text"]),
                   incidents=", ".join(map(str, content["incidents"])))
        records = area.answer(item["use"])["records"]
        yield from ((level + 1, text) for level, text in _statements(words, content["reasons"], records))
    else:
        yield from ((level + 1, text) for level, text in _report(area, words, item))


def _report(area, words, item):
    t, content = words.t, item["content"]
    yield 0, t("assistant.report_title", number=content["incident"]) if content["incident"] else \
        t("assistant.report_since", date=content["since"])
    yield 0, t("assistant.figures")
    for name, value in content["figures"].items():
        yield 1, t("assistant.figure", name=t(f"assistant.figure_{name}"), value="–" if value is None else value)
    records = area.answer(item["use"])["records"]
    for part in PARTS[content["view"]]:
        if content["parts"][part]:
            yield 0, t(f"assistant.part_{part}")
            yield from ((level + 1, text) for level, text in _statements(words, content["parts"][part], records))


def drafts(area, options, screen):
    found = [area.draft(options.number)] if options.number else area.drafts()
    words = _words(area, screen)
    if options.export and options.number:
        text = "\n".join("  " * level + line for level, line in _draft(area, words, found[0])) + "\n"
        try:
            with open(options.export, "x", encoding="utf-8", newline="\n") as file:
                file.write(text)
        except FileExistsError:
            raise Refused(problem("refused.file_exists", file=str(options.export))) from None
        except OSError:
            raise Refused(problem("refused.no_file", file=str(options.export))) from None
    if screen.as_json:
        screen.data(found[0] if options.number else found)
        return
    if options.export and options.number:
        screen.text("assistant.exported", file=str(options.export))
        return
    for item in found:
        for level, line in _draft(area, words, item) if options.number else list(_draft(area, words, item))[:2]:
            screen.line(line, level)
    if not found:
        screen.text("assistant.no_drafts")


def accept_draft(area, options, screen):
    result = area.accept_draft(options.number, options.by, options.owner, options.due)
    kind = area.draft(options.number)["kind"]
    if screen.as_json:
        screen.data({"draft": options.number, "state": "accepted", "result": None if result is None else str(result)})
    else:
        screen.text(f"assistant.accepted_{kind}", number=options.number, result="" if result is None else str(result))


def decline_draft(area, options, screen):
    area.decline_draft(options.number, options.reason, options.by)
    if screen.as_json:
        screen.data({"draft": options.number, "state": "declined"})
    else:
        screen.text("assistant.declined", number=options.number)


# --- comparison

def measure(area, options, screen):
    """Runs scenarios with a known cause in a copy of the database and compares the rules with the model."""
    area.people.need(options.by, "manage", "measure")
    names = area.simulation.causes()
    unknown = [name for name in options.scenarios if name not in names]
    if unknown:
        raise Refused(*(problem("refused.no_known_cause", name=name) for name in unknown))
    names = options.scenarios or names
    if not options.start:
        most = len(names) * (area.settings["queries"] + 2)
        if screen.as_json:
            screen.data({"scenarios": names, "least": len(names), "most": most})
        else:
            screen.text("assistant.measure_before", count=len(names), least=len(names), most=most)
        return
    if area.state() != "on":
        raise Refused(problem(f"refused.assistant_{area.state()}"))
    found = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        copy = Path(folder) / "copy.db"
        with contextlib.closing(sqlite3.connect(options.db)) as source, contextlib.closing(sqlite3.connect(copy)) as target:
            source.backup(target)
        with _opened(copy, options.catalogue) as other:
            for name in names:
                run = other.simulation.run(name, person=options.by)["run"]
                found.append(other.compare(run, _language(screen)))
                if not screen.as_json:
                    screen.line(_compared(screen.t, found[-1]))
    if screen.as_json:
        screen.data(found)
        return
    usable = [item for item in found if item["rules"]]
    for name in ("rules", "model"):
        counted = [item[name] for item in usable if item[name]]
        screen.text(f"assistant.measured_{name}", count=len(counted), not_allowed=sum(item["not_allowed"] for item in counted),
                    **{result: sum(item["result"] == result for item in counted) for result in ("right", "wrong", "unknown")})


def _compared(t, item):
    def said(found):
        return t(f"assistant.no_answer_{item['state']}") if found is None else t(f"assistant.result_{found['result']}")
    return t("assistant.compared", scenario=item["scenario"], rules=said(item["rules"]), model=said(item["model"]))
