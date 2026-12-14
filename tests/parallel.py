"""Runs the tests in several processes: python -m tests [MODULE ...] [--all] [--slowest N] [--workers N].

Without a module, it leaves out the tests marked with @slow. --all runs them too: before a commit, and when a large change is complete.
A named module always runs whole."""
import argparse
import concurrent.futures
import io
import os
import sys
import time
import unittest
import warnings

ONE_AFTER_ANOTHER = ("tests.test_collection.", "tests.test_localisation.TextsOfEquipment.")  # they use the same network addresses
FIRST = ("tests.test_sample.Readme.", "tests.test_equipment_scenarios.", "tests.test_safety.Scenarios.")  # the slowest ones
SHOWN = 10


def tests(suite):
    for item in suite:
        yield from tests(item) if isinstance(item, unittest.TestSuite) else [item]


def is_slow(test):
    """Whether the test or its class has the mark @slow."""
    return getattr(test, "slow", False) or getattr(getattr(test, test._testMethodName, None), "slow", False)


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
    parser.add_argument("--slowest", type=int, default=SHOWN, metavar="N", help="how many of the slowest tests are shown")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) * 2 // 3))
    options, loader = parser.parse_args(), unittest.defaultTestLoader
    present = list(tests(loader.loadTestsFromNames([f"tests.{name}" for name in options.modules]) if options.modules
                       else loader.discover("tests", top_level_dir=".")))
    found = [test.id() for test in present if options.all or options.modules or not is_slow(test)]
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
