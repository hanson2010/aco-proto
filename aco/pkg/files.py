"""Reading the JSON files that people maintain."""
import json

from .errors import problem


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_text(value):
    """Plain text, or one text for each language."""
    if isinstance(value, dict):
        return bool(value) and all(isinstance(text, str) and text.strip() for text in value.values())
    return isinstance(value, str) and bool(value.strip())


def read_json(path, problems):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        problems.append(problem("refused.bad_json", file=path.name, line=error.lineno, column=error.colno))
    except (OSError, UnicodeDecodeError):
        problems.append(problem("refused.bad_json", file=path.name, line=1, column=1))
    return None


def read_numbers(path, names, problems):
    """Settings that all have to be positive numbers. A name such as points.logs stands for a nested one."""
    content = read_json(path, problems)
    found = {}
    if content is None:
        return found
    for name in names:
        value = content
        for part in name.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if not is_number(value) or value <= 0:
            problems.append(problem("refused.bad_type_file", file=path.name, item=name))
        found[name] = value
    return found
