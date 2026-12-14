"""OPC UA over its binary protocol opc.tcp, without encryption: reads the present value of nodes. An address is a node id."""
import re
import struct
import time

from .answers import BadAnswer, Denied, NoValue, Stated

NAME, KIND, NUMBERS = "OPC UA", "stream", 2**16
ADDRESS = re.compile(r"(?:ns=(\d{1,5});)?(?:i=(\d{1,10})|s=([^\x00-\x1f]{1,120}))")
TOGETHER = 25  # nodes of one question; with the longest names it still fits the smallest allowed buffer
PLAIN = "http://opcfoundation.org/UA/SecurityPolicy#None"
CREATE, ACTIVATE, READ = 461, 467, 631  # the only services that are used; each answer has the number + 3
CHANNEL_S, SESSION_S = 3600, 600  # how long the server is asked to keep them
VALUE = 13  # the attribute with the present value
NUMBER = {1: "?", 2: "b", 3: "B", 4: "h", 5: "H", 6: "i", 7: "I", 8: "q", 9: "Q", 10: "f", 11: "d"}
DENIED = {0x801F, 0x8020, 0x8021}  # access denied, login invalid, login rejected
QUALITY = {0: "good", 1: "uncertain"}  # the first two bits of a status; otherwise bad


def cells(point):
    found = ADDRESS.fullmatch(str(point.get("address")))
    if not found or "form" in point or int(found[1] or 0) > 65535 or int(found[2] or 0) >= 2**32:
        return None
    return [(int(found[1] or 0), found[3] if found[2] is None else int(found[2]))]


def questions(points):
    return [(struct.pack("<dIi", 0, 3, len(group)) + b"".join(map(_wanted, group)), group)  # 3: no times
            for group in (points[place:place + TOGETHER] for place in range(0, len(points), TOGETHER))]


def _wanted(point):
    (space, name), = cells(point)
    node = struct.pack("<BHI", 2, space, name) if isinstance(name, int) else struct.pack("<BH", 3, space) + _text(name)
    return node + struct.pack("<I", VALUE) + _text(None) + struct.pack("<H", 0) + _text(None)


def _text(text):
    if text is None:
        return struct.pack("<i", -1)
    text = text.encode() if isinstance(text, str) else text
    return struct.pack("<i", len(text)) + text


# --- what is sent

def _message(kind, content):
    return kind + b"F" + struct.pack("<I", len(content) + 8) + content


def _request(place, service, content):
    """With the header that every service has. place: token of the session and number of the last request."""
    place["number"] += 1
    ticks = int((time.time() + 11644473600) * 10**7)  # since 1601
    return (struct.pack("<II", place["number"], place["number"]) + struct.pack("<BBH", 1, 0, service) + place["session"]
            + struct.pack("<qII", ticks, place["number"], 0) + _text(None) + struct.pack("<I", 0) + bytes(3) + content)


def frame(number, place, request, service=READ):
    place["used"] = time.monotonic()
    return _message(b"MSG", place["channel"] + _request(place, service, request))


def only_reads(sent):
    """One whole message: the greeting, the opening of a channel, a login, or reading."""
    if len(sent) < 8 or struct.unpack("<I", sent[4:8])[0] != len(sent):
        return False
    return sent[:4] in (b"HELF", b"OPNF") or (
        sent[:4] == b"MSGF" and sent[24:26] == b"\x01\x00" and len(sent) >= 28
        and struct.unpack("<H", sent[26:28])[0] in (CREATE, ACTIVATE, READ))


# --- what is received

class _Content:
    """Takes one item after the other."""

    def __init__(self, data):
        self.data, self.place = data, 0

    def bytes(self, count):
        found = self.data[self.place:self.place + count]
        if count < 0 or len(found) < count:
            raise BadAnswer()
        self.place += count
        return found

    def one(self, form):
        return struct.unpack(f"<{form}", self.bytes(struct.calcsize(f"<{form}")))[0]

    def text(self):
        size = self.one("i")
        return b"" if size < 0 else self.bytes(size)

    def many(self, take):
        return [take() for _ in range(max(self.one("i"), 0))]

    def node(self):
        """A node id as it is."""
        start, kind = self.place, self.one("B")
        if kind in (0, 1, 2, 4):
            self.bytes({0: 1, 1: 3, 2: 6, 4: 18}[kind])
        elif kind in (3, 5):
            self.one("H")
            self.text()
        else:
            raise BadAnswer()
        return self.data[start:self.place]

    def localised(self):
        mask = self.one("B")
        for bit in (1, 2):
            if mask & bit:
                self.text()

    def application(self):
        self.text(), self.text(), self.localised(), self.one("I"), self.text(), self.text(), self.many(self.text)

    def login(self):
        """One way to log in: its name, its kind and how it is encrypted."""
        name, kind = self.text(), self.one("I")
        self.text(), self.text()
        return name, kind, self.text().decode("utf-8", "replace")

    def endpoint(self):
        """The ways to log in, if this endpoint needs no encryption."""
        self.text(), self.application(), self.text()
        mode, _, logins = self.one("I"), self.text(), self.many(self.login)
        self.text(), self.one("B")
        return logins if mode == 1 else []

    def value(self):
        """One value with its quality, or None."""
        mask, raw = self.one("B"), None
        if mask & 1:
            kind = self.one("B")
            if kind and kind not in NUMBER:
                raise NoValue()  # no number; what follows cannot be read, so the points are asked one by one
            raw = float(self.one(NUMBER[kind])) if kind else None
        status = self.one("I") if mask & 2 else 0
        for bit, form in ((4, "q"), (16, "H"), (8, "q"), (32, "H")):
            if mask & bit:
                self.one(form)
        quality = QUALITY.get(status >> 30, "bad")
        return raw if raw is None or quality == "good" else Stated(raw, quality)


def _messages(data):
    """(kind, whether it is the last part, content) of every whole message."""
    place = 0
    while len(data) - place >= 8:
        size, = struct.unpack_from("<I", data, place + 4)
        if not 8 <= size <= 2**24:
            raise BadAnswer()
        if len(data) - place < size:
            return
        yield data[place:place + 3], data[place + 3:place + 4], data[place + 8:place + size]
        place += size


def complete(data, sent):
    return any(last in (b"F", b"A") for _, last, _ in _messages(data))


def _refuse(status):
    raise Denied() if status >> 16 in DENIED else BadAnswer()


def _answer(answer, sent, service):
    """The content of the answer to one request, after its header."""
    found, body = list(_messages(answer)), b""
    if not found or found[-1][1] != b"F":
        raise BadAnswer()
    asked = sent[-1] if isinstance(sent, tuple) else struct.unpack("<I", sent[20:24])[0]
    for kind, _, content in found:
        part = _Content(content)
        if kind == b"ERR":
            _refuse(part.one("I"))
        part.one("I")
        if kind == b"OPN":
            part.text(), part.text(), part.text()
        elif kind == b"MSG":
            part.one("I")
        else:
            raise BadAnswer()
        part.one("I")
        if part.one("I") != asked:
            raise BadAnswer()
        body += content[part.place:]
    content = _Content(body)
    kind = content.node()
    content.one("q"), content.one("I")
    status = content.one("I")
    if status >> 30 > 1:
        _refuse(status)
    if kind not in (struct.pack("<BBH", 1, 0, service + 3), struct.pack("<BHI", 2, 0, service + 3)) or content.one("B"):
        raise BadAnswer()
    content.many(content.text), content.node()
    if content.one("B"):  # an additional header
        content.text()
    return content


def place(table, exchange):
    """Greeting, channel, session and login."""
    url = f"opc.tcp://{table['address']}{table.get('path', '/')}"
    found = list(_messages(exchange(_message(b"HEL", struct.pack("<IIIII", 0, 65536, 65536, 2**23, 0) + _text(url)))))
    if not found or found[0][0] != b"ACK":
        if found and found[0][0] == b"ERR":
            _refuse(_Content(found[0][2]).one("I"))
        raise BadAnswer()
    now = {"number": 0, "session": bytes(2), "channel": b""}
    opening = struct.pack("<III", 0, 0, 1) + _text(None) + struct.pack("<I", CHANNEL_S * 1000)  # a new one, not encrypted
    sent = _message(b"OPN", bytes(4) + _text(PLAIN) + _text(None) * 2 + _request(now, 446, opening))
    content = _answer(exchange(sent), ("opening", now["number"]), 446)
    content.one("I")
    now["channel"] = content.bytes(8)  # its number and that of its token
    content.one("q")
    now["until"] = time.monotonic() + content.one("I") / 1000 * 0.75

    def ask(service, request):
        sent = frame(0, now, request, service)
        return _answer(exchange(sent), sent, service)

    content = ask(CREATE, _text("urn:aco") + _text("urn:aco") + b"\x02" + _text("ACO") + struct.pack("<I", 1)
                  + _text(None) * 2 + struct.pack("<i", 0) + _text(None) + _text(url) + _text("ACO") + _text(None) * 2
                  + struct.pack("<dI", SESSION_S * 1000, 0))
    content.node()
    now["session"] = content.node()
    now["idle"] = content.one("d") / 1000 * 0.75
    content.text(), content.text()
    user, _, password = table.get("access", "").partition(":")
    name = next((name for logins in content.many(content.endpoint) for name, kind, policy in logins
                 if kind == bool(user) and policy in ("", PLAIN)), None)
    if name is None:
        raise Denied()  # no such login, or only with encryption
    login = _text(name) + (_text(user) + _text(password) + _text(None) if user else b"")
    ask(ACTIVATE, _text(None) * 2 + struct.pack("<ii", 0, 0) + struct.pack("<BBHB", 1, 0, 324 if user else 321, 1)
        + _text(login) + _text(None) * 2)
    return now


def over(place):
    """Whether the server is about to end the channel or the session."""
    now = time.monotonic()
    return now > place["until"] or now - place["used"] > place["idle"]


def values(answer, sent, points):
    content = _answer(answer, sent, READ)
    count = content.one("i")
    if count != len(points):
        raise BadAnswer()
    return [content.value() for _ in points]
