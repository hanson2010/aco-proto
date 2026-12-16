"""Runs every scenario of the catalogue once and shows whether each gave its expected result: the first check of
docs/requirements/acceptance.md.

    python tools/acceptance.py [NAME ...] [--workers N]

Everything happens in a temporary folder: the sample airport is loaded as in the README, then each scenario runs in its own
copy of that database, several at once, with the commands a person would use. ACO only advises, as after a new start.
Ends with 1 if a scenario did not give its expected result.
"""
import argparse
import concurrent.futures
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PERSON = "Acceptance"


def aco(folder, database, *arguments):
    """Runs one command as PERSON. Returns its exit code, output and error output."""
    done = subprocess.run([sys.executable, "-m", "aco", "--lang", "en", *arguments, "--db", str(database), "--by", PERSON],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "ACO_HOME": str(folder / "home"), "PYTHONUTF8": "1"})
    return done.returncode, done.stdout, done.stderr


def prepare(folder):
    """The database with people, the airport, its measuring points and the failures, as the README loads them."""
    database = folder / "start.db"
    for arguments in (("person", PERSON, "--role", "admin"), ("load", "catalogue/airport", "--source", "airport"),
                      ("load-points",), ("load-failures",)):
        code, _, error = aco(folder, database, *arguments)
        if code:
            raise SystemExit(f"{' '.join(arguments)}: {error.strip()}")
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # so that a copy of the file alone has everything
    return database


def run(folder, start, name):
    """(name, result, wrong checks, seconds)."""
    database = folder / f"{name}.db"
    shutil.copy(start, database)
    began = time.monotonic()
    code, out, error = aco(folder, database, "run", name, "--json")
    seconds = time.monotonic() - began
    if code:
        return name, "refused", [error.strip() or out.strip()], seconds
    found = json.loads(out)
    if found["state"] != "finished":
        return name, found["state"], [], seconds
    wrong = [f"{check['check']}: expected {check['expected']}, found {check['found']}"
             for check in found["score"]["checks"] if not check["right"]]
    return name, "as expected" if found["score"]["right"] else "not as expected", wrong, seconds


def main():
    parser = argparse.ArgumentParser(prog="python tools/acceptance.py")
    parser.add_argument("names", nargs="*", metavar="NAME", help="scenarios; all of them without a name")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) * 2 // 3))
    options = parser.parse_args()
    names = options.names or sorted(path.stem for path in (ROOT / "catalogue" / "scenarios").glob("*.json"))
    began = time.monotonic()
    with tempfile.TemporaryDirectory() as place:
        folder = Path(place)
        start = prepare(folder)
        with concurrent.futures.ThreadPoolExecutor(options.workers) as pool:
            results = list(pool.map(lambda name: run(folder, start, name), names))
    width = max(map(len, names))
    for name, result, wrong, seconds in results:
        print(f"{name:{width}}  {result:16}  {seconds:6.1f} s")
        for line in wrong:
            print(f"{'':{width}}    {line}")
    right = sum(result == "as expected" for _, result, _, _ in results)
    print(f"{right} of {len(results)} scenarios gave their expected result, in {time.monotonic() - began:.0f} s")
    return 0 if right == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
