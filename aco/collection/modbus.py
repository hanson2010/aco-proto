"""Reading over Modbus TCP. There is no function for writing here."""
import struct

from .answers import BadAnswer, NoValue

NAME, KIND, NUMBERS = "Modbus TCP", "tcp", 65536
FUNCTIONS = {"coil": 1, "discrete": 2, "holding": 3, "input": 4}
FORMS = {"uint16": ">H", "int16": ">h", "uint32": ">I", "int32": ">i", "float32": ">f"}
MOST = {1: 2000, 2: 2000, 3: 125, 4: 125}  # values in one answer
HEADER = 6  # bytes before the length of the rest is known


def cells(point):
    """What the point occupies, so that nothing is used twice. None when address or form is wrong."""
    table, _, number = str(point.get("address")).partition(":")
    form = point.get("form")
    if table not in FUNCTIONS or not number.isascii() or not number.isdigit():
        return None
    if (form == "bit") != (FUNCTIONS[table] < 3) or form != "bit" and form not in FORMS:
        return None
    size = 1 if form == "bit" else struct.calcsize(FORMS[form]) // 2
    return [(table, int(number) + offset) for offset in range(size)] if int(number) + size <= 65536 else None


def questions(points):
    """(request, its points): neighbouring points are read together."""
    groups = []
    for point in sorted(points, key=lambda item: cells(item)[0]):
        own = cells(point)
        if groups:
            table, first, last, group = groups[-1]
            if table == own[0][0] and own[0][1] == last + 1 and own[-1][1] - first < MOST[FUNCTIONS[table]]:
                groups[-1] = table, first, own[-1][1], [*group, point]
                continue
        groups.append((own[0][0], own[0][1], own[-1][1], [point]))
    return [(struct.pack(">BHH", FUNCTIONS[table], first, last - first + 1), group)
            for table, first, last, group in groups]


def frame(number, unit, request):
    return struct.pack(">HHHB", number, 0, len(request) + 1, unit) + request


def only_reads(sent):
    return len(sent) == 12 and sent[7] in FUNCTIONS.values()


def rest(header):
    """Bytes that follow the header."""
    number, protocol, length = struct.unpack(">HHH", header)
    if protocol != 0 or not 2 <= length <= 254:
        raise BadAnswer()
    return length


def belongs(answer, sent):
    return answer[:2] == sent[:2]


def values(answer, sent, points):
    """One raw value for each point."""
    function, body = sent[7], answer[7:]
    if len(body) == 2 and body[0] == function | 0x80:
        raise NoValue()
    first, count = struct.unpack(">HH", sent[8:12])
    size = (count + 7) // 8 if function < 3 else 2 * count
    if len(body) != size + 2 or body[0] != function or body[1] != size or answer[6] != sent[6]:
        raise BadAnswer()
    found = []
    for point in points:
        offset = cells(point)[0][1] - first
        if function < 3:
            found.append(body[2 + offset // 8] >> offset % 8 & 1)
        else:
            found.append(struct.unpack_from(FORMS[point["form"]], body, 2 + 2 * offset)[0])
    return found
