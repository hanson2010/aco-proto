"""Runs the tests in several processes: python -m tests [MODULE ...] [--changed] [--all] [--slowest N] [--workers N].

Without a module, it leaves out the tests marked with @slow. --all runs them too: before a commit, and when a large change is complete.
A named module always runs whole. --changed chooses the modules that the files changed since the last commit can affect."""
import argparse
import concurrent.futures
import io
import os
import re
import subprocess
import sys
import time
import unittest
import warnings
from pathlib import Path

ONE_AFTER_ANOTHER = ("tests.test_collection.", "tests.test_localisation.TextsOfEquipment.")  # they use the same network addresses
FIRST = ("tests.test_sample.Readme.", "tests.test_equipment_scenarios.", "tests.test_safety.Scenarios.")  # the slowest ones
SHOWN = 10
# The areas in the order in which they may use each other, see docs/architecture.md: a change can affect those after it.
AREAS = ("people", "graph", "signals", "collection", "incidents", "actions", "simulation", "reviews", "assistant", "web")
TESTS = Path(__file__).parent


def tests(suite):
    for item in suite:
        yield from tests(item) if isinstance(item, unittest.TestSuite) else [item]


def is_slow(test):
    """Whether the test or its class has the mark @slow."""
    return getattr(test, "slow", False) or getattr(getattr(test, test._testMethodName, None), "slow", False)


def changed_modules():
    """The test modules that the changed files can affect, or None for all of them. A quick first check, not a full one."""
    found = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True,
                           cwd=TESTS.parent, check=True).stdout.splitlines()
    paths = [line[3:].split(" -> ")[-1].strip('"') for line in found]
    sources = {path.stem: path.read_text(encoding="utf-8") for path in TESTS.glob("test_*.py")}

    def uses(name, seen=()):
        """The areas that a test module imports, also through other test modules."""
        text = sources[name]
        areas = set(re.findall(r"^(?:from|import) aco\.(\w+)", text, re.M))
        for other in re.findall(r"^from \.(test_\w+) import", text, re.M):
            if other in sources and other not in seen:
                areas |= uses(other, (*seen, name))
        return areas

    chosen, areas = set(), set()
    for path in paths:
        parts = path.split("/")
        if path.startswith(("openspec/", ".github/")) or path in ("tests/parallel.py", "tests/__main__.py", "tools/full_load.py",
                                                                 ".gitignore"):
            continue  # nothing that the tests check
        if parts[0] == "tests" and path.endswith(".py") and parts[-1].startswith("test_"):
            chosen.add(Path(path).stem)
        elif path.startswith("tests/expected/") or parts[0] == "docs" or path == "README.md":
            chosen.add("test_sample")  # it runs the commands of the guide and compares saved results
        elif path.startswith(("aco/web/", "catalogue/plans.json")) or path == "tools/make_sample.py":
            chosen |= {"test_web", *(("test_sample",) if path.startswith("tools/") else ())}
        elif path.startswith("aco/locales/"):
            chosen |= {"test_localisation", "test_web"}
        elif len(parts) > 2 and parts[0] == "aco" and parts[1] in AREAS:
            areas |= set(AREAS[AREAS.index(parts[1]):])
        else:
            return None  # aco/pkg, the start of the program, tests/support.py, the catalogue: everything may use them
    return sorted(chosen | {name for name in sources if uses(name) & areas})


def run(chosen):
    """Number, seconds of each test, and the text of every problem."""
    warnings.simplefilter("error", ResourceWarning)
    found, times = [], []
    for name in chosen:
        out, began = io.StringIO(), time.perf_counter()
        result = unittest.TextTestRunner(out, verbosity=0).run(
            unittest.defaultTestLoader.loadTestsFromName(name))
        times.append((time.perf_counter() - began, name))
        if not result.wasSuccessful():
            found.append(out.getvalue())
    return times, found


def main():
    parser = argparse.ArgumentParser(prog="python -m tests")
    parser.add_argument("modules", nargs="*", metavar="MODULE", help="such as test_signals or test_signals.Intake")
    parser.add_argument("--all", action="store_true", help="also the slow tests")
    parser.add_argument("--changed", action="store_true", help="only the modules that the changes since the last commit can affect")
    parser.add_argument("--slowest", type=int, default=SHOWN, metavar="N", help="how many of the slowest tests are shown")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) * 2 // 3))
    options, loader = parser.parse_args(), unittest.defaultTestLoader
    named = bool(options.modules)
    if options.changed:
        modules = changed_modules()
        if modules == []:
            print("No changes that tests can check.")
            return False
        print("Changed:", "everything may be affected" if modules is None else " ".join(modules))
        options.modules += modules or []
    present = list(tests(loader.loadTestsFromNames([f"tests.{name}" for name in options.modules]) if options.modules
                       else loader.discover("tests", top_level_dir=".")))
    found = [test.id() for test in present if options.all or named or not is_slow(test)]
    together = [name for name in found if name.startswith(ONE_AFTER_ANOTHER)]
    groups = [group for group in [together, *([name] for name in found if name not in together)] if group]
    groups.sort(key=lambda group: not group[0].startswith(FIRST))
    began, seconds, problems = time.perf_counter(), [], []
    with concurrent.futures.ProcessPoolExecutor(options.workers) as pool:
        for times, texts in pool.map(run, groups):
            seconds += times
            problems += texts
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # problems can contain Chinese
    print("\n".join(problems))
    print("Slowest:", *(f"  {value:6.1f} s  {name}" for value, name in sorted(seconds, reverse=True)[:options.slowest]), sep="\n")
    print(f"{len(found)} tests, {len(problems)} with problems, {time.perf_counter() - began:.0f} s")
    if len(found) < len(present):
        print(f"{len(present) - len(found)} slow tests left out; python -m tests --all runs them too")
    return bool(problems) or not found
