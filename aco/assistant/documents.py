"""Documents that people load: text or Markdown files with a few lines about the document at the top."""
import datetime
import re
from pathlib import Path

from ..pkg.errors import Refused, problem

FIELDS = ("title", "version", "owner", "date", "language", "role", "outside")
ROLES = ("viewer", "user", "admin")
LONGEST = 1500  # characters of a passage


def read_documents(folder):
    """name -> document with its sections. Nothing is loaded when anything is wrong with one of them."""
    found, problems = {}, []
    paths = sorted(path for path in Path(folder).glob("*") if path.suffix.lower() in (".md", ".txt"))
    if not paths:
        problems.append(problem("refused.no_documents", folder=str(folder)))
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            problems.append(problem("refused.bad_document", file=path.name, item="UTF-8"))
            continue
        head = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
        fields = dict(line.split(":", 1) for line in head[1].splitlines() if ":" in line) if head else {}
        fields = {name.strip(): value.strip() for name, value in fields.items()}
        checks = {**{name: bool(fields.get(name)) for name in FIELDS}, "date": _is_date(fields.get("date")),
                  "role": fields.get("role") in ROLES, "outside": fields.get("outside") in ("yes", "no")}
        if path.stem in found:
            checks["name"] = False
        bad = [name for name, right in checks.items() if not right]
        problems += [problem("refused.bad_document", file=path.name, item=name) for name in bad]
        if not bad:
            found[path.stem] = {**{name: fields[name] for name in FIELDS}, "outside": fields["outside"] == "yes",
                                "sections": sections(head[2])}
            if not found[path.stem]["sections"]:
                problems.append(problem("refused.bad_document", file=path.name, item="text"))
    if problems:
        raise Refused(*problems)
    return found


def _is_date(text):
    try:
        return bool(datetime.date.fromisoformat(text or ""))
    except ValueError:
        return False


def sections(text):
    """(heading, text) for each section. A long one is divided between two paragraphs."""
    found, heading, part = [], "", []

    def add():
        kept = ""
        for paragraph in re.split(r"\n\s*\n", "\n".join(part).strip()):
            if kept and len(kept) + len(paragraph) > LONGEST:
                found.append((heading, kept))
                kept = ""
            kept = f"{kept}\n\n{paragraph}".strip()
        if kept:
            found.append((heading, kept))

    for line in text.splitlines():
        title = re.match(r"#{1,6}\s+(.+)", line)
        if title:
            add()
            heading, part = title[1].strip(), []
        else:
            part.append(line)
    add()
    return found
