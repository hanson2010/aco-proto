"""The model of the loaded airport for the help page: its types with their fields and rules, how types are related, and one resource
as an example. Everything is read from the catalogue and the graph, so that a new type appears without a change here."""
from collections import Counter


def fields(t, definition, values):
    """The filled fields of a resource with their values: [name, value], in the order of its type."""
    def text(value):
        return t("yes" if value else "no") if isinstance(value, bool) else t.format(value)
    return [[t.content(field["name"]), text(values[name])] for name, field in definition["fields"].items() if values.get(name) is not None]


def model(graph, runbooks, metrics, t):
    """runbooks: the definitions of the actions; metrics: type -> metric -> definition."""
    types, links = graph.types.resources, graph.links()
    resources = {item["id"]: item for item in graph.find() if item["in_use"]}
    acting = {kind: [t.content(item["name"]) for item in runbooks if kind in item["when"].get("types", ())] for kind in types}
    between = Counter((source.split(":")[1], relation, target.split(":")[1]) for source, relation, target in links)
    return {"kinds": {kind: {"safety": item.get("always_safety_critical", False), "place": item.get("location", False), "runbooks": acting[kind],
                             "fields": [[t.content(field["name"]), field["kind"], field.get("required", False), field.get("choices", [])]
                                        for field in item["fields"].values()],
                             "ranges": [[t.content(item["fields"][name]["name"]) for name in pair] for pair in item.get("ranges", ())]}
                      for kind, item in types.items()},
            "links": [[*key, count] for key, count in sorted(between.items())],
            "safety_critical": sum(item["safety_critical"] for item in resources.values()),
            "confidence_limit": graph.types.settings["confidence_limit"],
            "example": _example(resources, links, types, acting, metrics, t)}


def _example(resources, links, types, acting, metrics, t):
    """The resource that shows most of the model, with one of its relations to a resource of another type; None without any."""
    best = None
    for source, relation, target in links:
        one, other = resources.get(source), resources.get(target)
        if not one or not other or one["type"] == other["type"]:
            continue
        shows = (bool(acting[one["type"]]), len(fields(t, types[one["type"]], one["fields"])), len(metrics.get(one["type"], ())),
                 bool(other["fields"]))
        if best is None or shows > best[0]:  # links are sorted, so that the choice stays the same
            best = shows, one, relation, other
    if not best:
        return None
    _, one, relation, other = best
    return {"source": one["id"], "relation": relation, "target": other["id"], "safety": one["safety_critical"],
            "fields": fields(t, types[one["type"]], one["fields"]), "other": fields(t, types[other["type"]], other["fields"])}
