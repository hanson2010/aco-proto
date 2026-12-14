"""Reading views of a database as a JDBC driver for PostgreSQL does, over its protocol, version 3. An address is view.column.

JDBC itself is an interface of Java; what goes over the network is the protocol of each database. A view has one row."""
import hashlib
import re
import struct

from .answers import BadAnswer, Denied, NoValue

NAME, KIND, NUMBERS = "JDBC/PostgreSQL", "stream", 256
WORD = "[a-z_][a-z0-9_]{0,62}"
ADDRESS = re.compile(rf"({WORD})\.({WORD})")
SELECT = re.compile(rf'SELECT "{WORD}"(?:, "{WORD}")* FROM "{WORD}"'.encode())
VERSION = struct.pack(">I", 196608)
READ_ONLY = b"options\0-c default_transaction_read_only=on\0"
UNKNOWN = (b"42P01", b"42703")  # no such view or column


def cells(point):
    found = ADDRESS.fullmatch(str(point.get("address")))
    return [found.groups()] if found and "form" not in point else None


def questions(points):
    groups = {}
    for point in points:
        groups.setdefault(cells(point)[0][0], []).append(point)
    return [(f"SELECT {', '.join(chr(34) + cells(point)[0][1] + chr(34) for point in group)} FROM \"{view}\"".encode(), group)
            for view, group in groups.items()]


def _message(kind, content):
    return kind + struct.pack(">I", len(content) + 4) + content


def _messages(data):
    """(kind, content) of every whole message."""
    place = 0
    while len(data) - place >= 5:
        size, = struct.unpack_from(">I", data, place + 1)
        if not 4 <= size <= 2**20:
            raise BadAnswer()
        if len(data) - place <= size:
            return
        yield data[place:place + 1], data[place + 5:place + 1 + size]
        place += 1 + size


def _login(content):
    return struct.unpack(">I", content[:4])[0] if len(content) >= 4 else -1


def complete(data, sent):
    """Whether the answer ends here: ready for the next question, or a password is needed, or the login was refused."""
    return any(kind == b"Z" or kind == b"R" and _login(content) != 0 or kind == b"E" and sent[:1] != b"Q"
               for kind, content in _messages(data))


def _check(answer):
    """The messages of an answer without an error."""
    found = list(_messages(answer))
    for kind, content in found:
        if kind == b"E":
            code = next((field[1:] for field in content.split(b"\0") if field[:1] == b"C"), b"")
            if code[:2] == b"28" or code == b"42501":
                raise Denied()
            raise NoValue() if code in UNKNOWN else BadAnswer()
    return found


def place(table, exchange):
    user, _, password = table.get("access", "").partition(":")
    names = b"".join(text.encode() + b"\0" for text in (
        "user", user, "database", table.get("database", user), "application_name", "aco"))
    start = VERSION + names + READ_ONLY + b"\0"
    found = _check(exchange(struct.pack(">I", len(start) + 4) + start))
    if found and found[-1][0] == b"R":
        kind, salt = _login(found[-1][1]), found[-1][1][4:]
        if kind == 5:  # MD5
            inner = hashlib.md5(password.encode() + user.encode()).hexdigest().encode()
            password = "md5" + hashlib.md5(inner + salt).hexdigest()
        elif kind != 3:  # 3: as it is
            raise Denied()
        found = _check(exchange(_message(b"p", password.encode() + b"\0")))
    if not found or found[-1][0] != b"Z":
        raise BadAnswer()
    return True


def frame(number, place, request):
    return _message(b"Q", request + b"\0")


def only_reads(sent):
    """A login whose session cannot write, its password, or one SELECT from one view."""
    if len(sent) < 5:
        return False
    if sent[:1] in (b"Q", b"p"):
        if struct.unpack(">I", sent[1:5])[0] != len(sent) - 1 or sent[-1:] != b"\0":
            return False
        return sent[:1] == b"p" or SELECT.fullmatch(sent[5:-1]) is not None
    return struct.unpack(">I", sent[:4])[0] == len(sent) and sent[4:8] == VERSION and READ_ONLY in sent


def values(answer, sent, points):
    if not complete(answer, sent):
        raise BadAnswer()
    rows = [content for kind, content in _check(answer) if kind == b"D"]
    if not rows:
        raise NoValue()
    if len(rows) > 1:
        raise BadAnswer()
    found, offset = [], 2
    try:
        if struct.unpack_from(">H", rows[0])[0] != len(points):
            raise BadAnswer()
        for _ in points:
            size, = struct.unpack_from(">i", rows[0], offset)
            text, offset = rows[0][offset + 4:offset + 4 + max(size, 0)], offset + 4 + max(size, 0)
            found.append(None if size < 0 else {b"t": 1.0, b"f": 0.0}.get(text) if text in (b"t", b"f") else float(text))
    except (struct.error, ValueError):
        raise BadAnswer() from None
    return found
