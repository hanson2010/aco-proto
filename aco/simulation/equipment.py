"""Simulated controllers, devices and services, and how they are reached. They do not depend on the rest of ACO.

Modbus TCP and BACnet/IP are answered here, the other protocols in devices.py."""
import http.client
import socketserver
import ssl
import struct
import threading
from contextlib import suppress
from pathlib import Path

from .devices import DATAGRAMS, DEVICES

FORMS = {"uint16": ("H", 0, 65535), "int16": ("h", -32768, 32767), "uint32": ("I", 0, 2**32 - 1),
         "int32": ("i", -2**31, 2**31 - 1), "float32": ("f", None, None)}
READS = {1: "coil", 2: "discrete", 3: "holding", 4: "input"}
WRITES = (5, 6, 15, 16, 22, 23)
OBJECTS = {0: "analog-input", 1: "analog-output", 2: "analog-value", 3: "binary-input", 4: "binary-output",
           5: "binary-value"}


KEY = Path(__file__).with_name("simulated-key.pem")  # only for simulated equipment; everybody can read it
EXPORT = 5  # seconds between two messages of an application that sends by itself
WAIT = 10  # seconds to set up an encrypted connection


class Controller:
    """value(resource, metric): the present value, or None while the resource sends nothing.

    total(resource, metric): what a counter has counted, or None. trouble(): what is wrong with the interface now: None,
    silent, cut (answers end in the middle) or denied (the login is refused). quality(resource, metric): good, uncertain or bad;
    only OPC UA can pass it on."""

    def __init__(self, table, value, total=None, trouble=lambda: None, quality=lambda *point: "good"):
        self.table, self.value, self.total, self.trouble, self.quality = table, value, total, trouble, quality
        self.asked = self.writes = 0
        self.cells, self.session = {}, {}
        self.device = DEVICES[table["protocol"]](self) if table["protocol"] in DEVICES else None
        for point in () if self.device else table["points"]:
            kind, number = point["address"].split(":")
            size = 2 if point.get("form") in ("uint32", "int32", "float32") else 1
            for offset in range(size):
                self.cells[kind, int(number) + offset] = point, offset

    def denied(self):
        return self.trouble() == "denied"

    def cut(self, answer):
        return answer[:len(answer) // 2] if answer and self.trouble() == "cut" else answer

    def answer(self, frame, session=None):
        """The answer to one frame, or None for something that is no question. session: of its connection."""
        self.asked += 1
        if self.trouble() == "silent":
            return None
        try:
            if self.device:
                return self.cut(self.device.answer(frame, self.session if session is None else session))
            return self.cut(self._modbus(frame) if self.table["protocol"] == "Modbus TCP" else self._bacnet(frame))
        except (struct.error, IndexError, ValueError):  # too short, or something else
            return None

    def raw(self, point):
        """The value as the controller states it."""
        value = (self.total if point.get("counter") else self.value)(point["resource"], point["metric"])
        return None if value is None else value / point["scale"]

    # --- Modbus TCP

    def _modbus(self, frame):
        if len(frame) < 8:
            return None
        body = self._registers(frame[7:])
        return frame[:4] + struct.pack(">HB", len(body) + 1, frame[6]) + body

    def _registers(self, request):
        function = request[0]
        if function not in READS:
            self.writes += function in WRITES
            return bytes([function | 0x80, 1])
        first, count = struct.unpack(">HH", request[1:5])
        if not 1 <= count <= (2000 if function < 3 else 125):
            return bytes([function | 0x80, 3])
        words = []
        for number in range(first, first + count):
            word = self._word(READS[function], number)
            if word is None:
                return bytes([function | 0x80, 2])
            words.append(word)
        if function > 2:
            return bytes([function, 2 * count]) + b"".join(words)
        bits = bytearray((count + 7) // 8)
        for place, bit in enumerate(words):
            bits[place // 8] |= bit << place % 8
        return bytes([function, len(bits)]) + bytes(bits)

    def _word(self, kind, number):
        """Two bytes of a register, or a bit."""
        point, offset = self.cells.get((kind, number), (None, 0))
        raw = self.raw(point) if point else None
        if raw is None:
            return None
        if point["form"] == "bit":
            return int(raw != 0)
        form, low, high = FORMS[point["form"]]
        data = struct.pack(f">{form}", raw if low is None else min(max(round(raw), low), high))
        return data[2 * offset:2 * offset + 2]

    # --- BACnet/IP

    def _bacnet(self, frame):
        if len(frame) < 10 or frame[:2] != b"\x81\x0a" or frame[6] >> 4 != 0:
            return None
        body = self._property(frame[8], frame[9], frame[10:])
        return struct.pack(">BBHBB", 0x81, 0x0A, len(body) + 6, 1, 0) + body

    def _property(self, number, service, request):
        if service in (15, 16):  # WriteProperty, WritePropertyMultiple
            self.writes += 1
            return bytes([0x50, number, service, 0x91, 2, 0x91, 40])  # write access denied
        if service != 12:
            return bytes([0x60, number, 9])  # unknown service
        identifier, = struct.unpack(">I", request[1:5])
        point, _ = self.cells.get((OBJECTS.get(identifier >> 22), identifier & 0x3FFFFF), (None, 0))
        raw = self.raw(point) if point and request[5:] == b"\x19\x55" else None
        if raw is None:
            return bytes([0x50, number, service, 0x91, 1, 0x91, 31])  # unknown object
        value = bytes([0x91, int(raw != 0)]) if point["address"].startswith("binary") \
            else b"\x44" + struct.pack(">f", raw)
        return bytes([0x30, number, service]) + request[:7] + b"\x3e" + value + b"\x3f"


class Inside:
    """The way to a controller inside the program, with the same frames as on the network."""

    def __init__(self, controller, time):
        """time(): milliseconds until the answer, or None when the controller does not answer."""
        self.controller, self.time, self.answer_ms = controller, time, None

    def __call__(self, frame):
        self.answer_ms = self.time()
        answer = None if self.answer_ms is None else self.controller.answer(frame)
        if answer is None:
            raise TimeoutError()
        return answer

    def close(self):
        pass


class Network:
    """Controllers that answer over the network of this computer, each in its own thread."""

    def __init__(self, controllers, certificates=None):
        """controllers: (controller, (host, port)). An OSError means that an address is in use.

        certificates: the folder of the certificate with which a controller answers over HTTPS."""
        self.servers, self.threads = [], []
        try:
            for controller, address in controllers:
                if controller.device and controller.device.PUSHES:
                    server = _Sender(address)
                elif controller.table["protocol"] in DATAGRAMS:
                    server = _Udp(address, _Datagram)
                else:
                    server = _Tcp(address, _Stream if controller.device else _Connection)
                self.servers.append(server)
                server.controller, server.trust = controller, None
                if "certificate" in controller.table:
                    server.trust = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    server.trust.load_cert_chain(certificates / controller.table["certificate"], KEY)
        except OSError:
            self.close()
            raise
        for server in self.servers:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
            thread.start()
            self.threads.append(thread)

    def close(self):
        for server, _ in zip(self.servers, self.threads):
            server.shutdown()
        for thread in self.threads:
            thread.join()
        for server in self.servers:
            server.server_close()


class _Tcp(socketserver.ThreadingTCPServer):
    daemon_threads, block_on_close, allow_reuse_address = True, False, False


class _Udp(socketserver.UDPServer):
    max_packet_size = 2048


class _Connection(socketserver.StreamRequestHandler):
    disable_nagle_algorithm = True

    def handle(self):
        with suppress(OSError):
            while len(header := self.rfile.read(6)) == 6:
                length, = struct.unpack(">H", header[4:])
                answer = self.server.controller.answer(header + self.rfile.read(length))
                if answer is None:
                    return
                self.wfile.write(answer)


class _Stream(socketserver.StreamRequestHandler):
    """A connection of a protocol other than Modbus TCP, with a session of its own."""
    disable_nagle_algorithm = True

    def handle(self):
        with suppress(OSError, struct.error):
            if not self.server.trust:
                self._talk(self.rfile, self.wfile)
                return
            self.request.settimeout(WAIT)
            with self.server.trust.wrap_socket(self.request, server_side=True) as secure, \
                    secure.makefile("rb") as received, secure.makefile("wb", 0) as sent:
                self._talk(received, sent)

    def _talk(self, received, sent):
        controller, session = self.server.controller, {}
        while frame := controller.device.receive(received):
            answer = controller.answer(frame, session)
            if answer is None:
                received.read(1)  # it stays silent until the other side gives up
                return
            sent.write(answer)
            if controller.trouble() == "cut" or controller.device.ONE_ANSWER:
                return


class _Sender:
    """Sends by itself what applications report, to the address at which ACO receives it."""

    def __init__(self, address):
        self.address, self.stopped = address, threading.Event()

    def serve_forever(self, poll_interval):
        while True:
            if self.controller.trouble() != "silent":
                connection = http.client.HTTPConnection(*self.address, timeout=2)
                with suppress(OSError, http.client.HTTPException):  # nobody receives it now
                    connection.request("POST", "/v1/metrics", self.controller.cut(self.controller.device.export()),
                                       {"Content-Type": "application/json"})
                    connection.getresponse().read()
                    self.controller.asked += 1
                connection.close()
            if self.stopped.wait(EXPORT):
                return

    def shutdown(self):
        self.stopped.set()

    def server_close(self):
        pass


class _Datagram(socketserver.BaseRequestHandler):
    def handle(self):
        data, sender = self.request
        answer = self.server.controller.answer(data)
        if answer:
            sender.sendto(answer, self.client_address)
