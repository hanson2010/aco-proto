"""Who works at this computer, and the language before that is known."""
import json
import os
from pathlib import Path


def folder():
    if os.environ.get("ACO_HOME"):
        return Path(os.environ["ACO_HOME"])
    if os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "aco"
    return Path.home() / ".config" / "aco"


def read():
    try:
        content = json.loads((folder() / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return content if isinstance(content, dict) else {}


def save(**changes):
    folder().mkdir(parents=True, exist_ok=True)
    content = json.dumps({**read(), **changes}, ensure_ascii=False, indent=2)
    (folder() / "settings.json").write_text(content + "\n", encoding="utf-8")
