"""The plans of the airport, from catalogue/plans.json: drawings in which a shape stands for a resource, or only shows
the ground. A shape may open another plan. Without the file there are no plans.

A shape may name how it looks (look: grass, runway, building, tree, plane and so on; the page draws a plain shape for a
look it does not know), an icon beside its name (icon), how far it is turned (turn, in degrees), its size (size, of a
dot), a short painted text or caption (mark), one for each language if needed, and the gate whose aircraft it pictures
(gate: shown only while a flight is at that gate). Shapes of resources look like their type unless they name a look.
A shape is a box (x, y, width, height), a line through points, a dot, or an area: a closed polygon through its corners."""
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, is_text, read_json

FILE = "plans.json"
GEOMETRY = {"box": lambda found: len(found) == 4 and found[2] > 0 and found[3] > 0,
            "line": lambda found: len(found) >= 4 and len(found) % 2 == 0,
            "dot": lambda found: len(found) == 2,
            "area": lambda found: len(found) >= 6 and len(found) % 2 == 0}  # a closed polygon: x, y of each corner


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
             "shapes": [{key: t.content(value) if key == "mark" else value for key, value in shape.items()
                         if key != "plan" or value in kept}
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
    if not isinstance(shape, dict) or set(shape) - {"r", "plan", "label", "look", "icon", "turn", "size", "mark", "gate", *GEOMETRY}:
        return False
    kinds = [kind for kind in GEOMETRY if kind in shape]
    if len(kinds) != 1:
        return False
    points = shape[kinds[0]]
    return (isinstance(points, list) and all(map(is_number, points)) and GEOMETRY[kinds[0]](points)
            and ("r" not in shape or is_text(shape["r"])) and ("gate" not in shape or is_text(shape["gate"])) and ("plan" not in shape or shape["plan"] in names)
            and shape.get("label", True) in (True, "top", "right") and _word(shape.get("look", "-"), 24)
            and _word(shape.get("icon", "-"), 24)
            and is_number(shape.get("turn", 0)) and is_number(shape.get("size", 1)) and shape.get("size", 1) > 0
            and (_word(shape.get("mark", "-"), 24) if not isinstance(shape.get("mark"), dict)
                 else bool(shape["mark"]) and all(_word(value, 24) for value in shape["mark"].values())))


def _word(value, longest):
    return isinstance(value, str) and 0 < len(value.strip()) <= longest
