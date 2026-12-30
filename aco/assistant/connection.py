"""Asks the model over HTTP. Every fault of the model or the network becomes a state, never an error of ACO."""
import http.client
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, read_json
from . import chat_completions, claude

FORMATS = {"chat-completions": chat_completions, "claude": claude}
KEY = "ACO_LLM_API_KEY"  # the key is read only from here, never from a file
ENVIRONMENT = {"base_url": "ACO_LLM_BASE_URL", "model": "ACO_LLM_MODEL", "format": "ACO_LLM_FORMAT"}  # they replace the files
LOCAL = "assistant.local.json"  # settings of this computer that git does not keep; they replace those in assistant.json
SECRET = ("key", "token", "secret", "password")  # parts of names of fields that a settings file must not have
BY_ITSELF = 5  # incidents of a run about which ACO asks by itself, at most
LARGEST = 4_000_000  # bytes of an answer


def read_settings(folder):
    problems, local = [], Path(folder) / LOCAL
    content = read_json(Path(folder) / "assistant.json", problems)
    files = [content, *([read_json(local, problems)] if local.exists() else [])]
    if not problems:
        files = [found if isinstance(found, dict) else {} for found in files]
        secret = [name for found in files for name in found if any(part in name.lower() for part in SECRET)]
        if secret:
            raise Refused(*(problem("refused.secret_in_file", item=name, variable=KEY) for name in secret))
        content = {name: value for found in files for name, value in found.items()}
        given = {name: os.environ[variable].strip() for name, variable in ENVIRONMENT.items() if os.environ.get(variable, "").strip()}
        content |= given
        content.setdefault("by_itself", BY_ITSELF)
        address = content.get("base_url")
        parts = urllib.parse.urlsplit(address) if isinstance(address, str) else None
        checks = {"format": content.get("format") in FORMATS,
                  "base_url": address is None or parts is not None and parts.scheme in ("http", "https") and bool(parts.hostname),
                  "model": isinstance(content.get("model"), str) or address is None,
                  "form": content.get("form") in ("schema", "json"), "outside": isinstance(content.get("outside"), bool),
                  "seconds": is_number(content.get("seconds")) and content["seconds"] > 0,
                  "queries": isinstance(content.get("queries"), int) and content["queries"] >= 0,
                  "by_itself": type(content["by_itself"]) is int and content["by_itself"] >= 0}
        problems = [problem("refused.bad_type_file", file="assistant.json", item=item) if item not in given else
                    problem("refused.bad_variable", variable=ENVIRONMENT[item]) for item, fits in checks.items() if not fits]
    if problems:
        raise Refused(*problems)
    return content


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """The key and the records go only to the address in the settings."""

    def redirect_request(self, *_):
        return None


class Model:
    def __init__(self, settings):
        self.settings = settings
        self.key = os.environ.get(KEY, "").strip()

    def ask(self, system, text, form):
        """(state, answer). state: answered, late, failed or broken. answer: the content, or a short reason."""
        kind = FORMATS[self.settings["format"]]
        headers, body = kind.request(self.settings, self.key, system, text, form)
        request = urllib.request.Request(
            self.settings["base_url"].rstrip("/") + kind.PATH, json.dumps(body, ensure_ascii=False).encode("utf-8"),
            {"Content-Type": "application/json", **headers}, method="POST")
        try:
            with urllib.request.build_opener(NoRedirect).open(request, timeout=self.settings["seconds"]) as found:
                received = found.read(LARGEST)
        except urllib.error.HTTPError as error:
            error.close()
            return "failed", f"HTTP {error.code}"
        except TimeoutError:
            return "late", None
        except (OSError, ValueError, http.client.HTTPException) as error:
            late = isinstance(getattr(error, "reason", None), TimeoutError)
            return ("late", None) if late else ("failed", type(error).__name__)
        try:
            said = kind.answer(json.loads(received))
            return ("broken", "answer") if said is None else ("answered", json.loads(_inside(said)))
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            return "broken", "json"


def _inside(text):
    """Some models put the answer between two lines with ```."""
    text = text.strip()
    return text.split("\n", 1)[-1].rsplit("```", 1)[0] if text.startswith("```") else text
