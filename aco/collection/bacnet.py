"""Reading the present value of objects over BACnet/IP. There is no function for writing here."""
import struct

from .answers import BadAnswer, NoValue

NAME, KIND, NUMBERS = "BACnet/IP", "udp", 256
OBJECTS = {"analog-input": 0, "analog-output": 1, "analog-value": 2, "binary-input": 3, "binary-output": 4,
           "binary-value": 5}
READ_PROPERTY, PRESENT_VALUE = 12, 85
REQUEST, ANSWER, FAILURES = 0x00, 0x30, (0x50, 0x60, 0x70)  # error, reject, abort


def cells(point):
    """What the point occupies, so that nothing is used twice. None when address or form is wrong."""
    kind, _, number = str(point.get("address")).partition(":")
    if kind not in OBJECTS or not (number.isascii() and number.isdigit()) or int(number) >= 2**22 - 1:
        return None
    return None if "form" in point else [(kind, int(number))]  # every answer states its own form


def _object(point):
    (kind, number), = cells(point)
    return b"\x0c" + struct.pack(">I", OBJECTS[kind] << 22 | number) + bytes([0x19, PRESENT_VALUE])


def questions(points):
    return [(bytes([READ_PROPERTY]) + _object(point), [point]) for point in points]


def frame(number, unit, request):
    """Version 1, an answer is expected, answers of up to 1476 bytes, not in parts."""
    body = bytes([0x01, 0x04, REQUEST, 0x05, number]) + request
    return struct.pack(">BBH", 0x81, 0x0A, len(body) + 4) + body


def only_reads(sent):
    return len(sent) == 17 and sent[:2] == b"\x81\x0a" and sent[5] == 0x04 and sent[6] == REQUEST \
        and sent[9] == READ_PROPERTY


def _content(answer):
    """The part after the network headers."""
    if len(answer) < 7 or answer[0] != 0x81 or answer[1] != 0x0A or answer[4] != 1 \
            or struct.unpack(">H", answer[2:4])[0] != len(answer):
        raise BadAnswer()
    place, control = 6, answer[5]
    try:
        for bit in (0x20, 0x08):  # destination and source in other networks
            if control & bit:
                place += 3 + answer[place + 2]
        return answer[place + bool(control & 0x20):]
    except IndexError:
        raise BadAnswer() from None


def belongs(answer, sent):
    body = _content(answer)
    return len(body) >= 3 and body[0] & 0xF0 in (ANSWER, *FAILURES) and body[1] == sent[8]


def values(answer, sent, points):
    """The raw value as a list with one entry, for the one point."""
    body, asked = _content(answer), sent[10:]
    if body[0] & 0xF0 in FAILURES:
        raise NoValue()
    if body[0] != ANSWER or body[2] != READ_PROPERTY or body[3:3 + len(asked)] != asked:
        raise BadAnswer()
    value = body[3 + len(asked):]
    if len(value) < 3 or value[0] != 0x3E or value[-1] != 0x3F:
        raise BadAnswer()
    tag, size, data = value[1] >> 4, value[1] & 0x07, value[2:-1]
    if tag == 0 and not data:
        raise NoValue()
    if tag == 1 and not data:
        return [size]  # a boolean is its own length
    if size == 5 and data:
        size, data = data[0], data[1:]
    if value[1] & 0x08 or len(data) != size or not data:
        raise BadAnswer()
    if tag in (2, 9):
        return [int.from_bytes(data)]
    if tag == 3:
        return [int.from_bytes(data, signed=True)]
    if tag in (4, 5) and size == 4 * (tag - 3):
        return [struct.unpack(">f" if tag == 4 else ">d", data)[0]]
    raise NoValue()  # for example a text
