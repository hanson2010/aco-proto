"""Reading the sensors of servers over IPMI 1.5 (LAN, login with MD5). An address is sensor:NUMBER.

A server without Redfish answers this. The raw value is one byte; the table states its scale."""
import hashlib
import struct

from .answers import BadAnswer, Denied, NoValue

NAME, KIND, NUMBERS = "IPMI", "udp", 64
HEAD = b"\x06\x00\xff\x07"
APPLICATION, SENSOR = 0x06, 0x04
CHALLENGE, ACTIVATE, READ = (APPLICATION, 0x39), (APPLICATION, 0x3A), (SENSOR, 0x2D)
MD5, USER = 2, 2  # the kind of login, and the lowest level that may read sensors
NOT_PRESENT = (0xCB, 0xCD)


def cells(point):
    kind, _, number = str(point.get("address")).partition(":")
    fits = kind == "sensor" and number.isascii() and number.isdigit() and int(number) < 255 and "form" not in point
    return [int(number)] if fits else None


def questions(points):
    return [(bytes(cells(point)), [point]) for point in points]


def _sum(data):
    return bytes([-sum(data) & 0xFF])


def _message(number, command, data):
    first, second = bytes([0x20, command[0] << 2]), bytes([0x81, number << 2, command[1]]) + data
    return first + _sum(first) + second + _sum(second)


def _packet(session, sequence, key, message):
    """key: None before the login."""
    numbers = struct.pack("<I", session)
    if key is None:
        return HEAD + b"\x00" + struct.pack("<I", sequence) + numbers + bytes([len(message)]) + message
    order = struct.pack("<I", sequence)
    code = hashlib.md5(key + numbers + message + order + key).digest()
    return HEAD + bytes([MD5]) + order + numbers + code + bytes([len(message)]) + message


def _content(data):
    """The message inside a packet."""
    start = 14 if len(data) > 4 and data[4] == 0 else 30
    if len(data) <= start or data[:4] != HEAD or data[start - 1] != len(data) - start or len(data) - start < 7:
        raise BadAnswer()
    message = data[start:]
    if sum(message[:3]) & 0xFF or sum(message[3:]) & 0xFF:
        raise BadAnswer()
    return message


def _result(answer):
    """(completion code, data)"""
    message = _content(answer)
    if len(message) < 8:
        raise BadAnswer()
    return message[6], message[7:-1]


def place(table, exchange):
    """Logs in. Returns the session, whose packets are counted."""
    user, _, password = table.get("access", "").partition(":")
    user, key = (text.encode()[:16].ljust(16, b"\0") for text in (user, password))
    code, data = _result(exchange(_packet(0, 0, None, _message(1, CHALLENGE, bytes([MD5]) + user))))
    if code or len(data) != 20:
        raise Denied()
    session, = struct.unpack("<I", data[:4])
    code, data = _result(exchange(_packet(session, 0, key, _message(
        2, ACTIVATE, bytes([MD5, USER]) + data[4:] + struct.pack("<I", 1)))))
    if code or len(data) != 10:
        raise Denied()
    session, sequence = struct.unpack("<II", data[1:9])
    return {"session": session, "sequence": sequence, "key": key}


def frame(number, place, request):
    sent = _packet(place["session"], place["sequence"], place["key"], _message(number, READ, request))
    place["sequence"] = place["sequence"] % 0xFFFFFFFF + 1  # never 0
    return sent


def only_reads(sent):
    try:
        message = _content(sent)
    except BadAnswer:
        return False
    return (message[1] >> 2, message[5]) in (CHALLENGE, ACTIVATE, READ)


def belongs(answer, sent):
    one, other = _content(answer), _content(sent)
    return one[4:6] == other[4:6] and one[1] >> 2 == other[1] >> 2 | 1


def values(answer, sent, points):
    if not belongs(answer, sent):
        raise BadAnswer()
    code, data = _result(answer)
    if code in NOT_PRESENT:
        raise NoValue()
    if code or len(data) < 2:
        raise BadAnswer()
    if data[1] & 0x20 or not data[1] & 0x40:  # not available, or not watched
        raise NoValue()
    return [data[0]]
