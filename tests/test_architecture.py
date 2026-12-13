"""The import rules of docs/architecture.md."""
import ast
import tempfile
import unittest
from pathlib import Path

from .support import ROOT

AREAS = ("people", "graph", "signals", "collection", "incidents", "actions", "simulation", "reviews", "assistant", "web")  # each may use those before it
LEVELS = {"commands": 3, "service": 2, "store": 0}  # all other files of an area hold rules: level 1


def imports(path, package):
    """Every imported module of ACO, as the parts of its full name."""
    parts = path.relative_to(package.parent).with_suffix("").parts
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = list(parts[:len(parts) - node.level]) if node.level else []
            base += node.module.split(".") if node.module else []
            names = [".".join([*base, alias.name]) for alias in node.names]
        else:
            continue
        yield from (name.split(".") for name in names if name.split(".")[0] == package.name)


def allowed(own_area, own_file, area, file):
    if area == "pkg":
        return True
    if own_area == "pkg":
        return False
    own, other = LEVELS.get(own_file, 1), LEVELS.get(file, 1)
    if area != own_area:
        return file == "service" and own > 0 and AREAS.index(area) < AREAS.index(own_area)
    if own == 3:
        return other == 2
    return other < own or other == own == 1


def violations(package):
    for path in sorted(package.rglob("*.py")):
        inside = path.relative_to(package).with_suffix("").parts
        if len(inside) == 1:
            continue  # __main__ puts the parts together
        for name in imports(path, package):
            area, file = [*name[1:], "", ""][:2]
            if not allowed(inside[0], inside[1], area, file):
                yield f"{'/'.join(inside)} uses {'.'.join(name)}"


class Architecture(unittest.TestCase):
    def test_import_rules(self):
        self.assertEqual(list(violations(ROOT / "aco")), [])

    def test_broken_rules_are_found(self):
        with tempfile.TemporaryDirectory() as folder:
            package = Path(folder) / "aco"
            for name, text in (("pkg/a.py", "from ..graph import service"),
                               ("graph/store.py", "from . import queries"),
                               ("graph/queries.py", "from .service import Graph"),
                               ("graph/commands.py", "from .store import Store"),
                               ("graph/service.py", "from ..pkg import db\nfrom .store import Store"),
                               ("people/rules.py", "from ..graph import service"),
                               ("incidents/rules.py", "from ..simulation import service"),
                               ("collection/rules.py", "from ..incidents import service"),
                               ("actions/rules.py", "from ..simulation import service"),
                               ("reviews/building.py", "from ..simulation import service"),
                               ("signals/rules.py", "from ..graph import service\nfrom ..graph.store import Store")):
                (package / name).parent.mkdir(parents=True, exist_ok=True)
                (package / name).write_text(text, encoding="utf-8")
            self.assertEqual(list(violations(package)), [
                "actions/rules uses aco.simulation.service", "collection/rules uses aco.incidents.service",
                "graph/commands uses aco.graph.store.Store", "graph/queries uses aco.graph.service.Graph",
                "graph/store uses aco.graph.queries", "incidents/rules uses aco.simulation.service",
                "people/rules uses aco.graph.service", "pkg/a uses aco.graph.service",
                "signals/rules uses aco.graph.store.Store"])
