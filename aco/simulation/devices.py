"""Simulated devices and services for every protocol besides Modbus TCP and BACnet/IP. They share no code with the collection,
so that a mistake in one of them shows.

A device has answer(frame, session), which gives None for no answer, and over TCP receive(stream), which reads one frame.
session: a dict that lasts as long as the connection."""
import base64
import hashlib
import json
import re
import struct
import time

SALT = b"aco!"


class Device:
    PUSHES = ONE_ANSWER = False  # whether it sends by itself, and whether a connection ends after one answer

    def __init__(self, controller):
        self.controller, self.table = controller, controller.table
        self.user, _, self.password = self.table.get("access", "").partition(":")

    def values(self):
        """(point, raw value) of every point that has a value now."""
        for point in self.table["points"]:
            raw = self.controller.raw(point)
            if raw is not None:
                yield point, int(raw) if point.get("counter") else round(raw, 6)

    def refuse_write(self):
        self.controller.writes += 1


# --- SNMP version 2c

def _ber(tag, content):
    size = len(content)
    return bytes([tag]) + (bytes([size]) if size < 128 else b"\x82" + struct.pack(">H", size)) + content


def _take(data):
    """tag, content and the rest"""
    size, start = data[1], 2
    if size & 0x80:
        start = 2 + (size & 0x7F)
        size = int.from_bytes(data[2:start])
    if len(data) < start + size:
        raise ValueError()
    return data[0], data[start:start + size], data[start + size:]


def _oid(content):
    parts, value = [content[0] // 40, content[0] % 40], 0
    for digit in content[1:]:
        value = value << 7 | digit & 0x7F
        if not digit & 0x80:
            parts.append(value)
            value = 0
    return ".".join(map(str, parts))


class Snmp(Device):
    def answer(self, frame, session):
        _, message, _ = _take(frame)
        _, version, rest = _take(message)
        _, community, rest = _take(rest)
        kind, request, _ = _take(rest)
        if version != b"\x01" or community.decode() != self.table.get("access", "public") or self.controller.denied():
            return None  # an agent does not answer a wrong community
        _, number, rest = _take(request)
        _, _, rest = _take(rest)
        _, _, rest = _take(rest)
        _, pairs, _ = _take(rest)
        if kind == 0xA3:  # SetRequest
            self.refuse_write()
            return self._message(community, number, 17, 1, pairs)  # notWritable
        if kind != 0xA0:
            return self._message(community, number, 5, 0, pairs)
        known, found = {point["address"]: (point, raw) for point, raw in self.values()}, b""
        while pairs:
            _, pair, pairs = _take(pairs)
            _, identifier, _ = _take(pair)
            found += _ber(0x30, _ber(0x06, identifier) + self._value(*known.get(_oid(identifier), (None, None))))
        return self._message(community, number, 0, 0, found)

    @staticmethod
    def _value(point, raw):
        if point is None:
            return b"\x81\x00"  # noSuchInstance
        raw = round(raw)
        if point.get("counter"):
            return _ber(0x46, raw.to_bytes(raw.bit_length() // 8 + 1))
        return _ber(0x02, raw.to_bytes(raw.bit_length() // 8 + 1, signed=True))

    @staticmethod
    def _message(community, number, error, index, pairs):
        return _ber(0x30, b"\x02\x01\x01" + _ber(0x04, community) + _ber(0xA2, _ber(0x02, number) + bytes(
            [2, 1, error, 2, 1, index]) + _ber(0x30, pairs)))


# --- IPMI 1.5

class Ipmi(Device):
    def answer(self, frame, session):
        if frame[:4] != b"\x06\x00\xff\x07":
            return None
        kind, sequence, number = struct.unpack("<BII", frame[4:13])
        code, message = (frame[13:29], frame[30:]) if kind else (b"", frame[14:])
        command, data = (message[1] >> 2, message[5]), message[6:-1]
        if command == (6, 0x38):  # which logins there are: MD5, with a name
            return self._packet(message, 0, bytes([1, 0x04, 0x04, 0, 0, 0, 0, 0]))
        if command == (6, 0x39):
            right = data[1:17].rstrip(b"\0").decode() == self.user and not self.controller.denied()
            session.update(challenge=hashlib.md5(b"challenge" + frame).digest(), temporary=0x1001)
            return self._packet(message, 0, struct.pack("<I", 0x1001) + session["challenge"] if right else b"",
                                0 if right else 0x81)
        key = self.password.encode().ljust(16, b"\0")
        order, numbers = struct.pack("<I", sequence), struct.pack("<I", number)
        if kind != 2 or code != hashlib.md5(key + numbers + message + order + key).digest() or self.controller.denied():
            return None
        if command == (6, 0x3A) and number == session.get("temporary") and data[2:18] == session["challenge"]:
            session.update(number=0x2002, last=0)
            return self._packet(message, number, b"\x02" + struct.pack("<II", 0x2002, 1) + b"\x02", key=key)
        if number != session.get("number") or sequence <= session["last"]:
            return None  # unknown session, or a repeated packet
        session["last"] = sequence
        if command == (4, 0x2D):
            found = next((raw for point, raw in self.values() if point["address"] == f"sensor:{data[0]}"), None)
            if found is None:
                return self._packet(message, number, b"", 0xCB, key)
            return self._packet(message, number, bytes([min(max(round(found), 0), 255), 0x40, 0xC0]), key=key)
        if command == (6, 0x3B):  # a higher level than reading is not given
            return self._packet(message, number, b"\x02" if data[0] <= 2 else b"", 0 if data[0] <= 2 else 0x81, key)
        if command[0] == 0:  # chassis, for example switching the server off
            self.refuse_write()
        return self._packet(message, number, b"", 0xD4, key)  # the user may not do this

    @staticmethod
    def _packet(request, session, data, code=0, key=None):
        first = bytes([0x81, request[1] + 4])
        rest = bytes([0x20, request[4], request[5], code]) + data
        message = first + bytes([-sum(first) & 255]) + rest + bytes([-sum(rest) & 255])
        order, numbers, head = struct.pack("<I", 1 if key else 0), struct.pack("<I", session), b"\x06\x00\xff\x07"
        login = hashlib.md5(key + numbers + message + order + key).digest() if key else b""
        return head + bytes([2 if key else 0]) + order + numbers + login + bytes([len(message)]) + message


# --- HTTP: Redfish, REST and Prometheus

class Web(Device):
    ONE_ANSWER = True

    def receive(self, stream):
        lines = []
        while (line := stream.readline(65536)) not in (b"", b"\r\n"):
            lines.append(line)
        return b"".join([*lines, b"\r\n"]) if lines else None

    def answer(self, frame, session):
        head, *lines = frame.decode("latin-1").split("\r\n")
        method, path, _ = head.split(" ")
        headers = {name.lower(): value.strip() for name, _, value in (line.partition(":") for line in lines if line)}
        if method != "GET":
            self.refuse_write()
            return self._page(405, "Method Not Allowed", "text/plain", "")
        access = self.table.get("access")
        if access and (headers.get("authorization") != (
                "Basic " + base64.b64encode(access.encode()).decode() if ":" in access else "Bearer " + access)
                or self.controller.denied()):
            return self._page(401, "Unauthorized", "application/json", '{"error": "login refused"}')
        found = self.page(path)
        return self._page(200, "OK", *found) if found else self._page(404, "Not Found", "application/json", "{}")

    @staticmethod
    def _page(status, text, kind, content):
        content = content.encode()
        return (f"HTTP/1.1 {status} {text}\r\nContent-Type: {kind}\r\nContent-Length: {len(content)}\r\n"
                "Connection: close\r\n\r\n").encode() + content


class Document(Web):
    """JSON documents that contain every point at its place."""

    def page(self, path):
        if path not in {point["address"].split("#")[0] for point in self.table["points"]}:
            return None
        content = {"@odata.id": path, "Name": path.rsplit("/", 1)[-1]} if self.table["protocol"] == "Redfish" else {}
        for point, raw in self.values():
            name, pointer = point["address"].split("#")
            if name == path:
                put(content, pointer, raw)
        return "application/json", json.dumps(listed(content))


def put(content, pointer, value):
    *parts, last = pointer.split("/")[1:]
    for part in parts:
        content = content.setdefault(part, {})
    content[last] = value


def listed(content):
    """With lists where all names are numbers. A missing entry is null."""
    if not isinstance(content, dict):
        return content
    content = {name: listed(value) for name, value in content.items()}
    if content and all(name.isdigit() for name in content):
        return [content.get(str(number)) for number in range(max(map(int, content)) + 1)]
    return content


class Exporter(Web):
    def page(self, path):
        if path != self.table.get("path", "/metrics"):
            return None
        lines, named = ["# HELP process_open_fds Open files.", "# TYPE process_open_fds gauge", "process_open_fds 42"], set()
        for point, raw in self.values():
            name = point["address"].partition("{")[0]
            if name not in named:
                named.add(name)
                lines.append(f"# TYPE {name} {'counter' if point.get('counter') else 'gauge'}")
            lines.append(f"{point['address']} {raw}")
        return "text/plain; version=0.0.4", "\n".join(lines) + "\n"


# --- OpenTelemetry: the application sends by itself

class Application(Device):
    PUSHES = True

    def export(self):
        """The body of one request to /v1/metrics."""
        at, services = str(time.time_ns()), {}
        for point, raw in self.values():
            service, name = point["address"].split("/", 1)
            data = {"dataPoints": [{"timeUnixNano": at, **({"asInt": str(raw)} if point.get("counter") else {"asDouble": raw})}]}
            services.setdefault(service, []).append({"name": name, **(
                {"sum": {**data, "aggregationTemporality": 2, "isMonotonic": True}} if point.get("counter") else {"gauge": data})})
        return json.dumps({"resourceMetrics": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": service}}]},
            "scopeMetrics": [{"scope": {"name": "simulated"}, "metrics": metrics}]}
            for service, metrics in services.items()]}).encode()

    def answer(self, frame, session):
        """Inside the program: what would have arrived at the receiver."""
        return b"[" + self.export() + b"]"


# --- the protocol of PostgreSQL, version 3

class Postgres(Device):
    COLUMNS = re.compile(r'SELECT (.+) FROM "(\w+)"')

    def receive(self, stream):
        head = stream.read(4)
        if len(head) < 4:
            return None
        if head[0]:  # a kind of message; the first message of a connection has none
            head += stream.read(1)
            return head + stream.read(struct.unpack(">I", head[1:5])[0] - 4)
        return head + stream.read(struct.unpack(">I", head)[0] - 4)

    @staticmethod
    def _message(kind, content):
        return kind + struct.pack(">I", len(content) + 4) + content

    def _error(self, code, text, ready=True):
        fields = b"SERROR\0VERROR\0C" + code.encode() + b"\0M" + text.encode() + b"\0\0"
        return self._message(b"E", fields) + (self._ready() if ready else b"")

    def _ready(self):
        return self._message(b"Z", b"I")

    def answer(self, frame, session):
        if frame[0] == 0:
            if struct.unpack(">I", frame[4:8])[0] == 80877103:  # encryption is not offered
                return b"N"
            session["names"] = frame[8:].split(b"\0")
            return self._message(b"R", struct.pack(">I", 5) + SALT)
        if frame[:1] == b"p":
            inner = hashlib.md5((self.password + self.user).encode()).hexdigest().encode()
            right = b"md5" + hashlib.md5(inner + SALT).hexdigest().encode() + b"\0"
            if self.controller.denied() or frame[5:] != right or session.get("names", [b"", b""])[1].decode() != self.user:
                return self._error("28P01", "password authentication failed", ready=False)
            session["logged"] = True
            return (self._message(b"R", bytes(4)) + self._message(b"S", b"server_version\x0018.1\0")
                    + self._message(b"K", struct.pack(">II", 1, 2)) + self._ready())
        if frame[:1] != b"Q" or not session.get("logged") or self.controller.denied():
            return None
        text = frame[5:-1].decode()
        if not text.startswith("SELECT"):
            self.refuse_write()
            return self._error("25006", "cannot execute this in a read-only transaction")
        found = self.COLUMNS.fullmatch(text)
        if not found:
            return self._error("42601", "syntax error")
        names, view = re.findall(r'"(\w+)"', found[1]), found[2]
        known = {point["address"]: None for point in self.table["points"]}
        known |= {point["address"]: raw for point, raw in self.values()}
        if not any(address.startswith(f"{view}.") for address in known):
            return self._error("42P01", f'relation "{view}" does not exist')
        if any(f"{view}.{name}" not in known for name in names):
            return self._error("42703", "column does not exist")
        row = b""
        for name in names:
            value = known[f"{view}.{name}"]
            row += struct.pack(">i", -1) if value is None else struct.pack(">I", len(str(value))) + str(value).encode()
        fields = b"".join(name.encode() + b"\0" + struct.pack(">IHIhiH", 0, 0, 701, 8, -1, 0) for name in names)
        count = struct.pack(">H", len(names))
        return (self._message(b"T", count + fields) + self._message(b"D", count + row)
                + self._message(b"C", b"SELECT 1\0") + self._ready())


# --- MQTT 3.1.1: a broker that keeps the latest message of each topic

class Broker(Device):
    def receive(self, stream):
        return self._one(stream) or None

    @staticmethod
    def _one(stream):
        head = stream.read(2)
        while len(head) > 1 and head[-1] & 0x80:
            head += stream.read(1)
        size = sum((digit & 0x7F) << 7 * place for place, digit in enumerate(head[1:]))
        return head + stream.read(size)

    @staticmethod
    def _packet(kind, content):
        size, length = len(content), []
        while size > 127:
            length.append(size & 0x7F | 0x80)
            size >>= 7
        return bytes([kind, *length, size]) + content

    def answer(self, frame, session):
        """One frame can contain several packets."""
        found = b""
        while frame:
            place, size, shift = 1, 0, 0
            while True:
                size |= (frame[place] & 0x7F) << shift
                place, shift = place + 1, shift + 7
                if not frame[place - 1] & 0x80:
                    break
            answer = self._packet_answer(frame[0] >> 4, frame[place:place + size], session)
            if answer is None:
                return None
            found, frame = found + answer, frame[place + size:]
        return found

    def _packet_answer(self, kind, content, session):
        if kind == 1:
            size = struct.unpack(">H", content[10:12])[0]
            names = content[12 + size:]
            expected = b"".join(struct.pack(">H", len(text)) + text.encode() for text in (self.user, self.password))
            right = not self.controller.denied() and (not self.user or names == expected)
            session["logged"] = right
            return b"\x20\x02\x00" + (b"\0" if right else b"\5")
        if not session.get("logged") or self.controller.denied():
            return None
        if kind == 3:
            self.refuse_write()
            return None
        if kind == 12:
            return b"\xd0\x00"
        if kind != 8:
            return None
        wanted, rest = [], content[2:]
        while rest:
            size = struct.unpack(">H", rest[:2])[0]
            wanted.append(rest[2:2 + size].decode())
            rest = rest[3 + size:]
        messages = {}
        for point, raw in self.values():
            topic, pointer = point["address"].split("#")
            put(messages.setdefault(topic, {}), pointer, raw)
        return self._packet(0x90, content[:2] + bytes(len(wanted))) + b"".join(
            self._packet(0x31, struct.pack(">H", len(topic)) + topic.encode() + json.dumps(listed(messages[topic])).encode())
            for topic in wanted if topic in messages)


# --- OPC UA: the binary protocol without encryption

def _string(text):
    if text is None:
        return struct.pack("<i", -1)
    return struct.pack("<i", len(text.encode())) + text.encode()


class _Fields:
    """The fields of a request, one after the other."""

    def __init__(self, data):
        self.data = data

    def take(self, form):
        size = struct.calcsize("<" + form)
        found, self.data = struct.unpack("<" + form, self.data[:size]), self.data[size:]
        return found[0] if len(found) == 1 else found

    def string(self):
        size = max(self.take("i"), 0)
        found, self.data = self.data[:size], self.data[size:]
        return found.decode()

    def node(self):
        """As text, such as ns=2;s=name."""
        kind = self.take("B")
        if kind == 3:
            space, name = self.take("H"), self.string()
            return f"ns={space};s={name}"
        if kind > 2:
            raise ValueError()
        space, number = [lambda: (0, self.take("B")), lambda: self.take("BH"), lambda: self.take("HI")][kind]()
        return f"ns={space};i={number}" if space else f"i={number}"


class OpcUa(Device):
    NONE = "http://opcfoundation.org/UA/SecurityPolicy#None"
    STATUS = {"good": 0, "uncertain": 0x40930000, "bad": 0x808C0000}  # sensor not accurate, sensor failure
    CHANGES = ("i=673", "i=712", "i=488", "i=494", "i=500", "i=506", "i=700")  # write, call, change nodes, change history

    def receive(self, stream):
        head = stream.read(8)
        return head + stream.read(struct.unpack("<I", head[4:])[0] - 8) if len(head) == 8 else None

    @staticmethod
    def _message(kind, content):
        return kind + b"F" + struct.pack("<I", 8 + len(content)) + content

    def _error(self, status):
        return self._message(b"ERR", struct.pack("<I", status) + _string(None))

    @staticmethod
    def _response(numbers, service, handle, content, status=0):
        ticks = int(time.time() * 10**7) + 116444736 * 10**9
        return numbers + struct.pack("<BBHqIIBiBBB", 1, 0, service, ticks, handle, status, 0, 0, 0, 0, 0) + content

    def answer(self, frame, session):
        kind, fields = frame[:4], _Fields(frame[8:])
        if kind == b"HELF":
            session.clear()
            session.update(greeted=True, sequence=0)
            return self._message(b"ACK", struct.pack("<IIIII", 0, 65536, 65536, 0, 0))
        if kind not in (b"OPNF", b"MSGF") or not session.get("greeted"):
            return None
        opens, channel = kind == b"OPNF", fields.take("I")
        if opens:
            policy = fields.string()
            fields.string(), fields.string()
            if policy != self.NONE:
                return self._error(0x80550000)  # only without encryption
        elif (channel, fields.take("I")) != (7, session.get("token")):
            return self._error(0x80220000)  # no such channel
        sequence, request = fields.take("II")
        if sequence != session["sequence"] + 1:
            return self._error(0x80880000)
        session["sequence"] = sequence
        service, token = fields.node(), fields.node()
        _, handle, _ = fields.take("qII")
        fields.string(), fields.take("IBBB")
        numbers = struct.pack("<II", sequence, request)
        if opens:
            session["token"] = session.get("token", 0) + 1
            return self._message(b"OPN", struct.pack("<I", 7) + _string(self.NONE) + _string(None) * 2 + self._response(
                numbers, 449, handle, struct.pack("<IIIqI", 0, 7, session["token"], 0, 3600000) + _string(None)))
        number, content, status = self._service(service, token, fields, session)
        return self._message(b"MSG", struct.pack("<II", 7, session["token"]) + self._response(
            numbers, 397 if status else number, handle, content, status))

    def _service(self, service, token, fields, session):
        """Number of the answer, content and status."""
        if service == "i=461":
            session["created"] = True
            login = _string("login") + struct.pack("<I", bool(self.user)) + _string(None) * 3
            application = _string("urn:simulated") * 2 + b"\x02" + _string("Simulated controller") + struct.pack("<I", 0) \
                + _string(None) * 2 + struct.pack("<i", 0)
            url = f"opc.tcp://{self.table['address']}/"
            endpoint = _string(url) + application + _string(None) + struct.pack("<I", 1) + _string(self.NONE) \
                + struct.pack("<i", 1) + login + _string("http://opcfoundation.org/UA-Profile/Transport/uatcp-uasc-uabinary") + b"\0"
            return 464, b"\x01\x01" + struct.pack("<H", 1000) + b"\x01\x01" + struct.pack("<Hd", 2000, 600000) + _string(None) * 2 \
                + struct.pack("<i", 1) + endpoint + struct.pack("<i", 0) + _string(None) * 2 + struct.pack("<I", 0), 0
        if not session.get("created") or token != "ns=1;i=2000":
            return 0, b"", 0x80250000  # no such session
        if service == "i=467":
            fields.string(), fields.string(), fields.take("i")
            for _ in range(max(fields.take("i"), 0)):
                fields.string()
            kind, _, _ = fields.node(), fields.take("B"), fields.take("i")
            right = kind == "i=324" and fields.string() == "login" and (fields.string(), fields.string()) == (
                self.user, self.password) if self.user else kind == "i=321"
            session["logged"] = right and not self.controller.denied()
            return 470, _string(None) + struct.pack("<ii", 0, 0), 0 if session["logged"] else 0x801F0000
        if service == "i=473":
            session.clear()
            session.update(greeted=True, sequence=0, token=1)
            return 476, b"", 0
        if not session.get("logged") or self.controller.denied():
            return 0, b"", 0x80270000  # not logged in
        if service != "i=631":
            if service in self.CHANGES:
                self.refuse_write()
                return 0, b"", 0x801F0000  # access denied
            return 0, b"", 0x800B0000  # service not supported
        fields.take("dI")
        known, found = {point["address"]: None for point in self.table["points"]}, []
        known |= {point["address"]: (point, raw) for point, raw in self.values()}
        for _ in range(fields.take("i")):
            node, attribute = fields.node(), fields.take("I")
            fields.string(), fields.take("H"), fields.string()
            found.append(self._state(known, node, attribute))
        return 634, struct.pack("<i", len(found)) + b"".join(found) + struct.pack("<i", 0), 0

    def _state(self, known, node, attribute):
        """Value and status. Bit 1 stands for the value, bit 2 for the status."""
        if node not in known or attribute != 13 or known[node] is None:
            return struct.pack("<BI", 2, 0x80340000 if node not in known else 0x80350000 if attribute != 13 else 0x80310000)
        point, raw = known[node]
        value = struct.pack("<BQ", 9, raw) if point.get("counter") else struct.pack("<Bd", 11, raw)
        return b"\x03" + value + struct.pack("<I", self.STATUS[self.controller.quality(point["resource"], point["metric"])])


DEVICES = {"OPC UA": OpcUa, "SNMP": Snmp, "IPMI": Ipmi, "Redfish": Document, "REST": Document, "Prometheus": Exporter, "OTLP": Application,
           "JDBC/PostgreSQL": Postgres, "MQTT": Broker}
DATAGRAMS = ("BACnet/IP", "SNMP", "IPMI")
