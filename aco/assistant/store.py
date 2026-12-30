"""The tables of the assistant: documents, every use of the model, and its drafts."""
import json

from ..pkg.db import Database
from ..pkg.errors import Refused, problem

DOCUMENT = """
CREATE TABLE assistant_document (
    number INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    title TEXT NOT NULL,
    version TEXT NOT NULL,
    owner TEXT NOT NULL,
    date TEXT NOT NULL,
    language TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('viewer', 'duty-manager', 'engineer', 'supervisor', 'admin')),
    outside INTEGER NOT NULL,
    sections TEXT NOT NULL CHECK (json_valid(sections)),
    in_use INTEGER NOT NULL,
    person TEXT NOT NULL,
    loaded TEXT NOT NULL,
    UNIQUE (name, version)
) STRICT;
"""
SCHEMA = DOCUMENT + """CREATE TABLE assistant_use (
    number INTEGER PRIMARY KEY,
    task TEXT NOT NULL,
    subject TEXT,
    at TEXT NOT NULL,
    person TEXT NOT NULL,
    language TEXT NOT NULL,
    model TEXT,
    outside INTEGER NOT NULL,
    seconds REAL NOT NULL,
    state TEXT NOT NULL,
    sent TEXT NOT NULL CHECK (json_valid(sent)),
    input TEXT NOT NULL CHECK (json_valid(input)),
    output TEXT NOT NULL CHECK (json_valid(output)),
    records TEXT NOT NULL CHECK (json_valid(records)),
    result TEXT NOT NULL CHECK (json_valid(result)),
    judged TEXT CHECK (judged IN ('right', 'wrong')),
    judged_by TEXT
) STRICT;
CREATE TABLE assistant_draft (
    number INTEGER PRIMARY KEY,
    use INTEGER NOT NULL REFERENCES assistant_use (number),
    kind TEXT NOT NULL CHECK (kind IN ('runbook', 'lesson', 'report')),
    content TEXT NOT NULL CHECK (json_valid(content)),
    state TEXT NOT NULL DEFAULT 'proposed' CHECK (state IN ('proposed', 'accepted', 'declined')),
    person TEXT,
    decided TEXT,
    reason TEXT
) STRICT;
CREATE TABLE assistant_switch (
    number INTEGER PRIMARY KEY,
    used INTEGER NOT NULL,
    at TEXT NOT NULL,
    person TEXT NOT NULL
) STRICT;
"""
CONTENT = ("sent", "input", "output", "records", "result")


def dump(value):
    return json.dumps(value, ensure_ascii=False)


NAMED = f"""
CREATE TEMP TABLE documents_before AS SELECT * FROM assistant_document;
DROP TABLE assistant_document;
{DOCUMENT}
INSERT INTO assistant_document SELECT number, name, title, version, owner, date, language,
    CASE role WHEN 'duty-officer' THEN 'duty-manager' WHEN 'user' THEN 'engineer' ELSE role END,
    outside, sections, in_use, person, loaded FROM documents_before;
DROP TABLE documents_before;"""
UPGRADES = {2: """UPDATE assistant_draft SET content = json_set(content, '$.view', 'business')
    WHERE json_extract(content, '$.view') = 'airport';""", 3: NAMED, 4: NAMED}  # 2: the airport view became the business view; 3: other roles; 4: the duty officer became the duty manager


class Store(Database):
    def __init__(self, path, create=False, wait=5.0):
        super().__init__(path, area="assistant", version=4, schema=SCHEMA, create=create, wait=wait, upgrades=UPGRADES)

    def add(self, table, **values):
        names, marks = ", ".join(values), ", ".join("?" * len(values))
        return self.db.execute(f"INSERT INTO assistant_{table} ({names}) VALUES ({marks})",
                               tuple(values.values())).lastrowid

    def update(self, table, number, **values):
        names = ", ".join(f"{name} = ?" for name in values)
        self.db.execute(f"UPDATE assistant_{table} SET {names} WHERE number = ?", (*values.values(), number))

    def documents(self, in_use=True):
        return [{**dict(row), "sections": json.loads(row["sections"]), "outside": bool(row["outside"])} for row in self.rows(
            "SELECT * FROM assistant_document WHERE in_use OR NOT ? ORDER BY name, number", int(in_use))]

    def uses(self, number=None):
        """Newest last. Only a single one with everything that was sent and received."""
        names = "*" if number else "number, task, subject, at, person, language, model, outside, seconds, state, sent, judged, judged_by"
        found = [dict(row) for row in self.rows(
            f"SELECT {names} FROM assistant_use WHERE ?1 IS NULL OR number = ?1 ORDER BY number", number)]
        if number and not found:
            raise Refused(problem("refused.unknown_use", number=str(number)))
        return [{**item, **{name: json.loads(item[name]) for name in CONTENT if name in item}} for item in found]

    def judged(self):
        """The answers that people judged, oldest first, with their results."""
        return [{**dict(row), "result": json.loads(row["result"])} for row in self.rows(
            "SELECT number, task, subject, at, result, judged, judged_by FROM assistant_use"
            " WHERE judged IS NOT NULL AND state = 'answered' ORDER BY number")]

    def drafts(self, number=None):
        found = [{**dict(row), "content": json.loads(row["content"])} for row in self.rows(
            "SELECT * FROM assistant_draft WHERE ?1 IS NULL OR number = ?1 ORDER BY number", number)]
        if number and not found:
            raise Refused(problem("refused.unknown_draft", number=str(number)))
        return found

    def on(self):
        found = self.rows("SELECT used FROM assistant_switch ORDER BY number DESC LIMIT 1")
        return not found or bool(found[0]["used"])
