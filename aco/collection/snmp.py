"""Reading over SNMP version 2c. Only GetRequest is used. An address is an object identifier (OID)."""
import re

from .answers import BadAnswer, NoValue

NAME, KIND, NUMBERS = "SNMP", "udp", 2**31
OID = re.compile(r"1\.3(\.(0|[1-9][0-9]{0,9})){2,60}")
TOGETHER = 20  # points in one question
SEQUENCE, INTEGER, TEXT, EMPTY, IDENTIFIER, GET, RESPONSE = 0x30, 0x02, 0x04, 0x05, 0x06, 0xA0, 0xA2
UNSIGNED = (0x41, 0x42, 0x43, 0x46)  # Counter32, Gauge32, TimeTicks, Counter64
MISSING = (0x80, 0x81, 0x82, EMPTY)


def cells(point):
    address = str(point.get("address"))
    if not OID.fullmatch(address) or "form" in point or any(int(part) >= 2**32 for part in address.split(".")):
        return None
    return [address]


def questions(points):
    groups = [points[first:first + TOGETHER] for first in range(0, len(points), TOGETHER)]
    return [(b"".join(_item(SEQUENCE, _identifier(point["address"]) + _item(EMPTY, b"")) for point in group), group)
            for group in groups]


def place(table, exchange):
    return table.get("access", "public").encode()


def frame(number, community, request):
    content = _number(number) + _number(0) + _number(0) + _item(SEQUENCE, request)
    return _item(SEQUENCE, _number(1) + _item(TEXT, community) + _item(GET, content))


# --- writing and reading the encoding (BER)

def _item(tag, content):
    size = len(content)
    if size < 128:
        return bytes([tag, size]) + content
    length = size.to_bytes((size.bit_length() + 7) // 8)
    return bytes([tag, 0x80 | len(length)]) + length + content


def _number(value):
    return _item(INTEGER, value.to_bytes(value.bit_length() // 8 + 1, signed=True))


def _identifier(address):
    first, second, *rest = map(int, address.split("."))
    data = bytes([first * 40 + second])
    for part in rest:
        digits = [part & 0x7F]
        while part := part >> 7:
            digits.append(part & 0x7F | 0x80)
        data += bytes(reversed(digits))
    return _item(IDENTIFIER, data)


def _items(data):
    """(tag, content) of everything in data."""
    found, place = [], 0
    while place < len(data):
        try:
            tag, size, place = data[place], data[place + 1], place + 2
            if size & 0x80:
                count = size & 0x7F
                if not 1 <= count <= 4:
                    raise BadAnswer()
                size, place = int.from_bytes(data[place:place + count]), place + count
        except IndexError:
            raise BadAnswer() from None
        if place + size > len(data):
            raise BadAnswer()
        found.append((tag, data[place:place + size]))
        place += size
    return found


def _opened(data):
    """(kind, request number, error, [(identifier, tag, value)]) of a message."""
    try:
        (outer, content), = _items(data)
        (_, version), _, (kind, content) = _items(content)
        (_, number), (_, error), _, (_, pairs) = _items(content)
        found = []
        for _, pair in _items(pairs):
            (tag, identifier), value = _items(pair)
            if tag != IDENTIFIER:
                raise BadAnswer()
            found.append((identifier, *value))
    except ValueError:
        raise BadAnswer() from None
    if outer != SEQUENCE or version != b"\x01":
        raise BadAnswer()
    return kind, number, int.from_bytes(error), found


def only_reads(sent):
    try:
        return _opened(sent)[0] == GET
    except BadAnswer:
        return False


def belongs(answer, sent):
    return _opened(answer)[1] == _opened(sent)[1]


def values(answer, sent, points):
    kind, number, error, found = _opened(answer)
    asked = _opened(sent)
    if kind != RESPONSE or number != asked[1]:
        raise BadAnswer()
    if error:
        raise NoValue()
    if [item[0] for item in found] != [item[0] for item in asked[3]]:
        raise BadAnswer()
    return [None if tag in MISSING else int.from_bytes(content) if tag in UNSIGNED
            else int.from_bytes(content, signed=True) if tag == INTEGER else None for _, tag, content in found]
