"""Commands of the resource graph."""
from ..pkg import cli
from .service import Graph


def add_commands(commands, common, t):
    """commands: the place for new commands; common: options that every command has."""
    def command(name, run, create=False):
        return cli.add_command(commands, common, t, name,
                               lambda options, screen: _with_graph(run, options, screen, create))

    added = command("load", load, create=True)
    added.add_argument("folder", metavar="FOLDER", help=t("help.load_folder"))
    added.add_argument("--source", metavar="NAME", required=True, help=t("help.load_source"))
    added.add_argument("--check", action="store_true", help=t("help.load_check"))
    added = command("find", find)
    added.add_argument("--type", metavar="TYPE", help=t("help.find_type"))
    added.add_argument("--domain", choices=("IT", "MEC"), help=t("help.find_domain"))
    added.add_argument("--location", metavar="ID", help=t("help.find_location"))
    added.add_argument("--criticality", choices=("P0", "P1", "P2", "P3"), help=t("help.find_criticality"))
    added.add_argument("--system", metavar="SYSTEM", help=t("help.find_system"))
    added.add_argument("--tag", metavar="TAG", help=t("help.find_tag"))
    for name, run in (("show", show), ("impact", impact), ("causes", causes), ("history", history)):
        command(name, run).add_argument("id", metavar="ID", help=t("help.id"))
    command("pending", pending)
    command("confirm", confirm).add_argument("entry", metavar="ENTRY", nargs="+", help=t("help.entry"))
    command("conflicts", conflicts)
    added = command("decide", decide)
    added.add_argument("number", metavar="NUMBER", type=int, help=t("help.decide_number"))
    added.add_argument("--use", choices=("current", "other"), required=True, help=t("help.decide_use"))
    command("stale", stale)


def _with_graph(run, options, screen, create):
    with Graph(options.db, options.catalogue, create=create) as graph:
        screen.zone = graph.zone
        run(graph, options, screen)


# --- words ----------------------------------------------------------------------------------

def field_name(graph, t, identifier, field):
    if not field.startswith("fields."):
        return t(f"field.{field}")
    name = field.removeprefix("fields.")
    definition = graph.types.resources.get(identifier.split(":")[1], {}).get("fields", {})
    return t.content(definition[name]["name"]) if name in definition else name


def value_text(graph, t, field, value):
    if value is None or value == []:
        return "–"
    if isinstance(value, bool):
        return t("yes" if value else "no")
    if field in ("status", "origin"):
        return t(f"{field}.{value}")
    if field == "system":
        return t.content(graph.types.systems.get(value, value))
    if isinstance(value, list):
        return ", ".join(value)
    if isinstance(value, dict):
        return t.content(value)
    return t.format(value)


def resource_line(t, resource):
    return f"{resource['id']}  {t.content(resource['name'])}  {resource['criticality']}"


# --- commands -------------------------------------------------------------------------------

def load(graph, options, screen):
    count = graph.load(options.folder, options.source, options.by, check=options.check)
    if screen.as_json:
        screen.data({**count, "saved": not options.check})
        return
    screen.text("load.checked" if options.check else "load.done", source=options.source)
    for name, number in count.items():
        if number or name not in ("conflicts", "pending"):
            screen.text(f"load.{name}", indent=1, count=number)


def show(graph, options, screen):
    resource = graph.show(options.id)
    if screen.as_json:
        screen.data(resource)
        return
    t = screen.t
    screen.line(f"{resource['id']}  {t.content(resource['name'])}")
    screen.text("show.type", 1, value=t.content(graph.types.resources[resource["type"]]["name"]))
    screen.text("show.domain", 1, value=resource["domain"])
    screen.text("show.criticality", 1, value=resource["criticality"])
    if resource["safety_critical"]:
        screen.text("show.safety", 1)
    for field in ("location", "team", "system", "status", "tags"):
        if resource[field]:
            screen.text(f"show.{field}", 1, value=value_text(graph, t, field, resource[field]))
    for field, value in resource["fields"].items():
        screen.text("show.field", 1, name=field_name(graph, t, resource["id"], f"fields.{field}"),
                    value=value_text(graph, t, field, value))
    screen.text("show.source", 1, source=resource["source"], origin=t(f"origin.{resource['origin']}"),
                confidence=resource["confidence"])
    if resource["confirmed_at"]:
        screen.text("show.confirmed", 1, person=resource["confirmed_by"], time=screen.time(resource["confirmed_at"]))
    if not resource["in_use"]:
        screen.text("show.waiting", 1)
    for other, kind, source, used in graph.around(resource["id"]):
        screen.text("show.relation" if used else "show.relation_waiting", 1,
                    relation=t.content(graph.types.side(kind, source)), id=other)


def find(graph, options, screen):
    found = graph.find(kind=options.type, domain=options.domain, location=options.location,
                       criticality=options.criticality, tag=options.tag, system=options.system)
    if screen.as_json:
        screen.data(found)
        return
    for resource in found:
        screen.line(resource_line(screen.t, resource))
    screen.text("find.count", count=len(found))


def impact(graph, options, screen):
    result = graph.impact(options.id)
    if screen.as_json:
        screen.data(result)
        return
    _title(graph, screen, "impact.title", options.id)
    if result["services"]:
        screen.text("impact.services")
        _hits(graph, screen, result["services"], options.id)
    else:
        screen.text("impact.no_services")
    if result["resources"]:
        screen.text("impact.resources")
        _hits(graph, screen, result["resources"], options.id)
    else:
        screen.text("impact.none")
    _left_out(screen, result)


def causes(graph, options, screen):
    result = graph.causes(options.id)
    if screen.as_json:
        screen.data(result)
        return
    hits = sorted(result["resources"] + result["services"],
                  key=lambda hit: (len(hit["path"]), hit["criticality"], hit["id"]))
    if hits:
        _title(graph, screen, "causes.title", options.id)
        _hits(graph, screen, hits, options.id)
    else:
        screen.text("causes.none")
    _left_out(screen, result)


def _title(graph, screen, key, identifier):
    screen.text(key, name=f"{screen.t.content(graph.show(identifier)['name'])} ({identifier})")


def _hits(graph, screen, hits, start):
    t = screen.t
    for hit in hits:
        screen.line(resource_line(t, hit), 1)
        steps = [t("query.step", id=step["id"], relation=t.content(graph.types.relations[step["relation"]]["name"]))
                 for step in hit["path"]]
        screen.line(" → ".join([start, *steps]), 2)


def _left_out(screen, result):
    if result["left_out"]:
        screen.text("query.left_out", count=len(result["left_out"]))


def pending(graph, options, screen):
    waiting = graph.pending()
    if screen.as_json:
        screen.data(waiting)
        return
    for entry in waiting:
        screen.text("pending.line", entry=entry["entry"], confidence=entry["confidence"], source=entry["source"])
    if not waiting:
        screen.text("pending.none")


def confirm(graph, options, screen):
    entry = " ".join(options.entry)
    graph.confirm(entry, options.by)
    if screen.as_json:
        screen.data({"confirmed": entry})
    else:
        screen.text("confirm.done", entry=entry, person=options.by)


def conflicts(graph, options, screen):
    found = graph.conflicts()
    if screen.as_json:
        screen.data(found)
        return
    t = screen.t
    for conflict in found:
        field = conflict["field"]
        screen.text("conflicts.line", number=conflict["number"], entry=conflict["entry"],
                    field=field_name(graph, t, conflict["entry"], field), owner=conflict["owner"],
                    current=value_text(graph, t, field, conflict["current"]), source=conflict["source"],
                    other=value_text(graph, t, field, conflict["other"]))
    if not found:
        screen.text("conflicts.none")


def decide(graph, options, screen):
    graph.decide(options.number, options.use == "other", options.by)
    if screen.as_json:
        screen.data({"decided": options.number, "use": options.use})
    else:
        screen.text("conflicts.replaced" if options.use == "other" else "conflicts.kept", number=options.number,
                    person=options.by)


def history(graph, options, screen):
    found = graph.history(options.id)
    if screen.as_json:
        screen.data(found)
        return
    t = screen.t
    for change in found:
        values = {"time": screen.time(change["at"]), "entry": change["entry"], "source": change["source"],
                  "person": change["person"]}
        if change["field"]:
            values.update(field=field_name(graph, t, change["entry"], change["field"]),
                          old=value_text(graph, t, change["field"], change["old"]),
                          new=value_text(graph, t, change["field"], change["new"]))
        screen.text(f"history.{change['change']}", **values)


def stale(graph, options, screen):
    found = graph.stale()
    if screen.as_json:
        screen.data(found)
        return
    for entry in found:
        screen.text("stale.line", entry=entry["entry"], time=screen.time(entry["checked_at"]))
    if not found:
        screen.text("stale.none", count=graph.types.settings["recheck_days"])
