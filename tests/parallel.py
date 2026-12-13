"""Runs the tests in several processes: python -m tests [MODULE ...] [--workers N]."""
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


def names(suite):
    for item in suite:
        yield from names(item) if isinstance(item, unittest.TestSuite) else [item.id()]


def run(tests):
    """Number, seconds of each test, and the text of every problem."""
    warnings.simplefilter("error", ResourceWarning)
    found, times = [], []
    for name in tests:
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
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) * 2 // 3))
    options, loader = parser.parse_args(), unittest.defaultTestLoader
    found = list(names(loader.loadTestsFromNames([f"tests.{name}" for name in options.modules]) if options.modules
                       else loader.discover("tests", top_level_dir=".")))
    together = [name for name in found if name.startswith(ONE_AFTER_ANOTHER)]
    groups = [group for group in [together, *([name] for name in found if name not in together)] if group]
    groups.sort(key=lambda group: not group[0].startswith(FIRST))
    began, seconds, problems = time.perf_counter(), [], []
    with concurrent.futures.ProcessPoolExecutor(options.workers) as pool:
        for times, texts in pool.map(run, groups):
            seconds += times
            problems += texts
    print("\n".join(problems))
    print("Slowest:", *(f"  {value:6.1f} s  {name}" for value, name in sorted(seconds, reverse=True)[:SHOWN]), sep="\n")
    print(f"{len(found)} tests, {len(problems)} with problems, {time.perf_counter() - began:.0f} s")
    return bool(problems) or not found
