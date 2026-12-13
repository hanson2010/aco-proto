"""Simulated controllers. They answer questions over Modbus TCP and BACnet/IP and do not depend on the rest of ACO."""
import socketserver
import struct
import threading
from contextlib import suppress

FORMS = {"uint16": ("H", 0, 65535), "int16": ("h", -32768, 32767), "uint32": ("I", 0, 2**32 - 1),
         "int32": ("i", -2**31, 2**31 - 1), "float32": ("f", None, None)}
READS = {1: "coil", 2: "discrete", 3: "holding", 4: "input"}
WRITES = (5, 6, 15, 16, 22, 23)
OBJECTS = {0: "analog-input", 1: "analog-output", 2: "analog-value", 3: "binary-input", 4: "binary-output",
           5: "binary-value"}


class Controller:
    """value(resource, metric): the present value, or None while the resource sends nothing."""

    def __init__(self, table, value):
        self.table, self.value = table, value
        self.asked = self.writes = 0
        self.cells = {}
        for point in table["points"]:
            kind, number = point["address"].split(":")
            size = 2 if point.get("form") in ("uint32", "int32", "float32") else 1
            for offset in range(size):
                self.cells[kind, int(number) + offset] = point, offset

    def answer(self, frame):
        """The answer to one frame, or None for something that is no question."""
        self.asked += 1
        try:
            return self._modbus(frame) if self.table["protocol"] == "Modbus TCP" else self._bacnet(frame)
        except struct.error:  # too short
            return None

    def _raw(self, point):
        value = self.value(point["resource"], point["metric"])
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
        raw = self._raw(point) if point else None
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
        raw = self._raw(point) if point and request[5:] == b"\x19\x55" else None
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

    def __init__(self, controllers):
        """controllers: (controller, (host, port)). An OSError means that an address is in use."""
        self.servers, self.threads = [], []
        try:
            for controller, address in controllers:
                tcp = controller.table["protocol"] == "Modbus TCP"
                server = (_Tcp if tcp else _Udp)(address, _Connection if tcp else _Datagram)
                server.controller = controller
                self.servers.append(server)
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


class _Datagram(socketserver.BaseRequestHandler):
    def handle(self):
        data, sender = self.request
        answer = self.server.controller.answer(data)
        if answer:
            sender.sendto(answer, self.client_address)
