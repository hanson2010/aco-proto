"""What the protocols over HTTP have in common: one question is one GET request, and the connection ends with its answer."""
import base64
import http.client
import io
import json
import re

from .answers import BadAnswer, Denied, NoValue

PATH = re.compile(r"/[!-\"$-~]*")  # no spaces, no #
REQUEST = re.compile(rb"GET /[!-~]* HTTP/1\.1\r\n(?:[A-Za-z-]+: [ -~]+\r\n)+\r\n")


class _Received:
    """Received bytes in the form that http.client reads."""

    def __init__(self, data):
        self.data = data

    def makefile(self, mode):
        return io.BytesIO(self.data)


def place(table):
    """Where to ask, and the login: user:password, or a token without a colon."""
    access, login = table.get("access"), None
    if access:
        login = "Basic " + base64.b64encode(access.encode()).decode() if ":" in access else "Bearer " + access
    return {"host": table["address"], "login": login, "path": table.get("path", "/metrics")}


def frame(place, path, accept):
    lines = [f"GET {path} HTTP/1.1", f"Host: {place['host']}", f"Accept: {accept}", "Connection: close"]
    if place["login"]:
        lines.append(f"Authorization: {place['login']}")
    return ("\r\n".join(lines) + "\r\n\r\n").encode()


def only_reads(sent):
    return REQUEST.fullmatch(sent) is not None


def body(answer):
    response = http.client.HTTPResponse(_Received(answer), method="GET")
    try:
        response.begin()
        content = response.read()
    except (http.client.HTTPException, OSError, ValueError):
        raise BadAnswer() from None
    if response.status in (401, 403):
        raise Denied()
    if response.status == 404:
        raise NoValue()
    if response.status != 200:  # also for a redirection, which could lead to another computer
        raise BadAnswer()
    return content


def number(value):
    """A JSON value as a number, or None."""
    return float(value) if isinstance(value, (int, float)) else None


def at(content, pointer):
    """The value at a JSON pointer (RFC 6901), or None."""
    for part in pointer.split("/")[1:]:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(content, list) and part.isascii() and part.isdigit() and int(part) < len(content):
            content = content[int(part)]
        elif isinstance(content, dict) and part in content:
            content = content[part]
        else:
            return None
    return content


def read_json(data):
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        raise BadAnswer() from None
