"""The plans of the airport, from catalogue/plans.json: drawings in which a shape stands for a resource, or only shows
the ground. A shape may open another plan. Without the file there are no plans."""
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, is_text, read_json

FILE = "plans.json"
GEOMETRY = {"box": lambda found: len(found) == 4 and found[2] > 0 and found[3] > 0,
            "line": lambda found: len(found) >= 4 and len(found) % 2 == 0,
            "dot": lambda found: len(found) == 2}


def read_plans(catalogue, resources, t):
    """The plans with their titles. Shapes of resources that are not loaded are left out, and so are plans of such places."""
    path = Path(catalogue) / FILE
    if not path.exists():
        return []
    problems = []
    content = read_json(path, problems)
    if problems:
        raise Refused(*problems)
    found = content.get("plans") if isinstance(content, dict) else None
    if not isinstance(found, list) or not found:
        raise Refused(problem("refused.bad_type_file", file=FILE, item="plans"))
    names = [item.get("id") if isinstance(item, dict) else None for item in found]
    wrong = [str(name or number) for number, (name, item) in enumerate(zip(names, found))
             if not _fits(item, names) or names.count(name) > 1]
    if wrong:
        raise Refused(*(problem("refused.bad_type_file", file=FILE, item=name) for name in wrong))
    kept = {item["id"] for item in found if "location" not in item or item["location"] in resources}
    return [{"id": item["id"], "location": item.get("location"), "size": item["size"],
             "title": t.content(item["name"] if "name" in item else resources[item["location"]]["name"]),
             "shapes": [{key: value for key, value in shape.items() if key != "plan" or value in kept}
                        for shape in item["shapes"] if "r" not in shape or shape["r"] in resources]}
            for item in found if item["id"] in kept]


def _fits(item, names):
    if not isinstance(item, dict) or not is_text(item.get("id")):
        return False
    size, shapes, name = item.get("size"), item.get("shapes"), item.get("name")
    return (isinstance(size, list) and len(size) == 2 and all(is_number(value) and value > 0 for value in size)
            and ("location" in item and is_text(item["location"]) or isinstance(name, dict) and name
                 and all(map(is_text, name.values())))
            and isinstance(shapes, list) and all(_shape(shape, names) for shape in shapes))


def _shape(shape, names):
    if not isinstance(shape, dict) or set(shape) - {"r", "plan", "label", *GEOMETRY}:
        return False
    kinds = [kind for kind in GEOMETRY if kind in shape]
    if len(kinds) != 1:
        return False
    points = shape[kinds[0]]
    return (isinstance(points, list) and all(map(is_number, points)) and GEOMETRY[kinds[0]](points)
            and ("r" not in shape or is_text(shape["r"])) and ("plan" not in shape or shape["plan"] in names)
            and shape.get("label", True) in (True, "top"))
