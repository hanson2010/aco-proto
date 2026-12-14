"""Reading the latest messages that a broker keeps (MQTT 3.1.1). An address is topic#pointer into a JSON message.

Every question has a connection of its own, so that the broker sends all kept messages again and none is left from before.
It can send them after its answer to the ping, so the answer ends when all topics are there, or when nothing follows."""
import re
import struct

from . import web
from .answers import BadAnswer, Denied, NoValue

NAME, KIND, NUMBERS = "MQTT", "stream", 65535
ADDRESS = re.compile(r"([^#+\s\0]+)#(/\S+)")
CONNECT, CONNECTED, PUBLISH, SUBSCRIBE, SUBSCRIBED, PING, PONG = 0x10, 0x20, 0x30, 0x82, 0x90, b"\xc0\x00", 0xD0
WILL = 0x04  # a message that the broker would send later
ONE_ANSWER, QUIET = True, 0.3  # seconds without anything new until a topic counts as missing


def cells(point):
    found = ADDRESS.fullmatch(str(point.get("address")))
    return [found.groups()] if found and "form" not in point else None


def questions(points):
    topics = sorted({cells(point)[0][0] for point in points})
    return [(b"".join(_text(topic) + b"\0" for topic in topics), points)]


def _text(text):
    data = text.encode()
    return struct.pack(">H", len(data)) + data


def _packet(kind, content):
    size, length = len(content), b""
    while True:
        size, digit = divmod(size, 128)
        length += bytes([digit | (0x80 if size else 0)])
        if not size:
            return bytes([kind]) + length + content


def _packets(data):
    """(first byte, content) of every whole packet."""
    place = 0
    while place < len(data):
        size, shift, start = 0, 0, place + 1
        while True:
            if start >= len(data):
                return
            if shift > 21:
                raise BadAnswer()
            size, shift, start = size | (data[start] & 0x7F) << shift, shift + 7, start + 1
            if not data[start - 1] & 0x80:
                break
        if start + size > len(data):
            return
        yield data[place], data[start:start + size]
        place = start + size


def complete(data, sent):
    if sent[0] == CONNECT:
        return any(kind == CONNECTED for kind, _ in _packets(data))
    return enough(data, sent) and _topics(sent) <= {_topic(content) for kind, content in _packets(data) if kind & 0xF0 == PUBLISH}


def enough(data, sent):
    """Whether the broker has answered, although messages can still follow."""
    return {SUBSCRIBED, PONG} <= {kind for kind, _ in _packets(data)}


def _topic(content):
    size = struct.unpack(">H", content[:2])[0] if len(content) >= 2 else len(content)
    if len(content) < 2 + size:
        raise BadAnswer()
    return content[2:2 + size]


def _topics(sent):
    rest, found = next(_packets(sent))[1][2:], set()
    while rest:
        found.add(_topic(rest))
        rest = rest[3 + len(_topic(rest)):]
    return found


def place(table, exchange):
    user, _, password = table.get("access", "").partition(":")
    flags = 0x02 | (0xC0 if user else 0)  # nothing is kept for ACO after the connection
    content = _text("MQTT") + bytes([4, flags]) + struct.pack(">H", 120) + _text("aco")
    answer = list(_packets(exchange(_packet(CONNECT, content + (_text(user) + _text(password) if user else b"")))))
    if not answer or answer[0][0] != CONNECTED or len(answer[0][1]) != 2:
        raise BadAnswer()
    if answer[0][1][1]:
        raise Denied()
    return True


def frame(number, place, request):
    return _packet(SUBSCRIBE, struct.pack(">H", number + 1) + request) + PING


def only_reads(sent):
    try:
        found = list(_packets(sent))
    except BadAnswer:
        return False
    whole = sum(len(_packet(*packet)) for packet in found) == len(sent)
    return whole and bool(found) and all(
        kind in (SUBSCRIBE, PING[0]) or kind == CONNECT and len(content) > 7 and not content[7] & WILL
        for kind, content in found)


def values(answer, sent, points):
    if not enough(answer, sent):
        raise BadAnswer()
    messages, accepted = {}, False
    for kind, content in _packets(answer):
        if kind == SUBSCRIBED:
            accepted = any(code != 0x80 for code in content[2:])
        elif kind & 0xF0 == PUBLISH:
            if kind & 0x06:  # only messages without confirmation were asked for
                raise BadAnswer()
            topic = _topic(content)
            messages[topic.decode("utf-8", "replace")] = content[2 + len(topic):]
    if not accepted:
        raise NoValue()
    found = []
    for point in points:
        topic, pointer = cells(point)[0]
        found.append(web.number(web.at(web.read_json(messages[topic]), pointer)) if topic in messages else None)
    return found
