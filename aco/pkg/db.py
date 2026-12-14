"""One SQLite file for all areas. Each area has its own tables and its own version."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .errors import Refused, problem

LEAST_SQLITE = (3, 37, 0)  # STRICT tables
VERSIONS = "CREATE TABLE IF NOT EXISTS area_version (area TEXT PRIMARY KEY, version INTEGER NOT NULL) STRICT"


class Database:
    def __init__(self, path, area, version, schema, create=False, wait=5.0, upgrades=None):
        path = Path(path)
        if sqlite3.sqlite_version_info < LEAST_SQLITE:
            raise Refused(problem("refused.old_sqlite", version=sqlite3.sqlite_version,
                                  least=".".join(map(str, LEAST_SQLITE))))
        if not create and not path.exists():
            raise Refused(problem("refused.no_database", file=str(path)))
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=wait, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA foreign_keys = ON")
            self._prepare(path, area, version, schema, upgrades or {})
            self.db.execute("PRAGMA journal_mode = WAL")  # reading goes on while another area writes
            self.db.execute("PRAGMA synchronous = NORMAL")
        except Refused:
            self.db.close()
            raise
        except sqlite3.DatabaseError as error:
            self.db.close()
            if getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_BUSY:
                raise Refused(problem("refused.busy")) from None
            raise Refused(problem("refused.bad_database", file=str(path))) from None

    def _prepare(self, path, area, version, schema, upgrades):
        """upgrades: version -> statements that make it from the one before."""
        tables = {row[0] for row in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if tables and "area_version" not in tables:
            raise Refused(problem("refused.bad_database", file=str(path)))
        found = self.rows("SELECT version FROM area_version WHERE area = ?", area) if tables else []
        if not found:
            # executescript keeps the whole creation in one transaction
            self.db.executescript(f"BEGIN IMMEDIATE; {VERSIONS}; {schema}"
                                  f" INSERT INTO area_version VALUES ('{area}', {int(version)}); COMMIT;")
        elif found[0][0] != version:
            missing = range(found[0][0] + 1, version + 1)
            if not missing or any(number not in upgrades for number in missing):
                raise Refused(problem("refused.bad_database", file=str(path)))
            try:
                self.db.executescript(f"BEGIN IMMEDIATE; {' '.join(upgrades[number] for number in missing)}"
                                      f" UPDATE area_version SET version = {int(version)} WHERE area = '{area}';"
                                      " COMMIT;")
            except sqlite3.DatabaseError:
                if self.db.in_transaction:
                    self.db.execute("ROLLBACK")
                raise

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.close()

    @contextmanager
    def change(self, keep=True):
        """One transaction: everything is written, or nothing."""
        try:
            self.db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError:
            raise Refused(problem("refused.busy")) from None
        try:
            yield
            self.db.execute("COMMIT" if keep else "ROLLBACK")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def rows(self, query, *values):
        return self.db.execute(query, values).fetchall()
