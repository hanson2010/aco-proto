"""The tables of the collection area, and the buffer, which is a file of its own."""
import json

from ..pkg.db import Database

EXCHANGE = """
CREATE TABLE collection_exchange (
    run INTEGER NOT NULL,
    file TEXT NOT NULL,
    at INTEGER NOT NULL,
    content TEXT NOT NULL CHECK (json_valid(content)),
    PRIMARY KEY (run, file)
) STRICT, WITHOUT ROWID;
"""
SCHEMA = """
CREATE TABLE collection_table (
    file TEXT PRIMARY KEY,
    content TEXT NOT NULL CHECK (json_valid(content)),
    person TEXT NOT NULL,
    loaded TEXT NOT NULL
) STRICT;
CREATE TABLE collection_refusal (
    number INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    controller TEXT NOT NULL,
    request TEXT NOT NULL
) STRICT;
""" + EXCHANGE
BUFFER = """
CREATE TABLE buffer_reading (
    run INTEGER NOT NULL,
    at INTEGER NOT NULL,
    resource TEXT NOT NULL,
    metric TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    quality TEXT NOT NULL,
    PRIMARY KEY (run, at, resource, metric)
) STRICT, WITHOUT ROWID;
"""


class Store(Database):
    def __init__(self, path, create=False, wait=5.0):
        super().__init__(path, area="collection", version=3, schema=SCHEMA, create=create, wait=wait,
                         upgrades={2: EXCHANGE, 3: "DROP TABLE collection_exchange;" + EXCHANGE})  # 3: for each run

    def replace(self, tables, person, loaded):
        with self.change():
            self.db.execute("DELETE FROM collection_table")
            self.db.executemany("INSERT INTO collection_table VALUES (?, ?, ?, ?)", [
                (table["file"], json.dumps(table, ensure_ascii=False), person, loaded) for table in tables])

    def tables(self):
        return [json.loads(row["content"]) for row in self.rows("SELECT * FROM collection_table ORDER BY file")]

    def keep_exchanges(self, exchanges):
        with self.change():
            self.db.executemany("INSERT OR REPLACE INTO collection_exchange VALUES (?, ?, ?, ?)", [
                (item["run"], item["file"], item["at"], json.dumps(item, ensure_ascii=False)) for item in exchanges])

    def exchanges(self, run):
        """file -> the last exchange of the run with its controller."""
        return {row["file"]: json.loads(row["content"]) for row in self.rows("SELECT * FROM collection_exchange WHERE run = ?", run)}

    def refuse(self, at, controller, request):
        self.db.execute("INSERT INTO collection_refusal (at, controller, request) VALUES (?, ?, ?)",
                        (at, controller, request))


class Buffer(Database):
    """Readings that ACO does not have yet. It works without the database of ACO."""

    def __init__(self, path):
        super().__init__(path, area="buffer", version=1, schema=BUFFER, create=True)

    def keep(self, run, events, oldest):
        """Adds readings and drops those from before oldest."""
        with self.change():
            self.db.executemany("INSERT OR IGNORE INTO buffer_reading VALUES (?, ?, ?, ?, ?, ?, ?)", [
                (run, event["at"], event["resource"], event["metric"], event["value"], event["unit"], event["quality"])
                for event in events])
            self.db.execute("DELETE FROM buffer_reading WHERE run = ? AND at < ?", (run, oldest))

    def runs(self):
        return [row[0] for row in self.rows("SELECT DISTINCT run FROM buffer_reading ORDER BY run")]

    def oldest(self, run, count):
        return [dict(row) for row in self.rows(
            "SELECT * FROM buffer_reading WHERE run = ? ORDER BY at, resource, metric LIMIT ?", run, count)]

    def remove(self, readings):
        with self.change():
            self.db.executemany("DELETE FROM buffer_reading WHERE run = ? AND at = ? AND resource = ? AND metric = ?",
                                [(item["run"], item["at"], item["resource"], item["metric"]) for item in readings])
