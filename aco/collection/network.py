"""Connections to controllers over the network. Every request and answer is one frame of the protocol."""
import contextlib
import http.server
import json
import socket
import ssl
import threading
import time

from . import otlp
from .answers import BadAnswer
from .tables import network_address

WAIT = 2.0  # seconds for an answer
MOST = 8 * 2**20  # bytes of one answer
KEPT = 100  # messages that nobody has asked for yet


class Network:
    """Connects when the first frame is sent, and again after a failure."""

    def __init__(self, table, protocol, certificates=None):
        """certificates: the folder of the certificate that the table names. Nothing else is trusted."""
        self.address, self.protocol, self.socket = network_address(table["address"]), protocol, None
        self.trusted = ssl.create_default_context(cafile=certificates / table["certificate"]) if "certificate" in table else None

    def __call__(self, frame):
        """The answer to a frame. An OSError means that there is none."""
        try:
            if self.protocol.KIND == "udp":
                return self._udp(frame)
            if self.protocol.KIND == "tcp":
                return self._tcp(frame)
            return self._until_complete(frame)
        except (OSError, BadAnswer):
            self.close()
            raise

    def close(self):
        if self.socket:
            with contextlib.suppress(OSError):
                self.socket.close()
        self.socket = None

    def _left(self, end):
        left = end - time.monotonic()
        if left <= 0:
            raise TimeoutError()
        self.socket.settimeout(left)

    def _udp(self, frame):
        if not self.socket:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.socket.connect(self.address)
        self.socket.send(frame)
        end = time.monotonic() + WAIT
        while True:
            self._left(end)
            answer = self.socket.recv(2048)
            with contextlib.suppress(BadAnswer):  # anybody can send something here
                if self.protocol.belongs(answer, frame):
                    return answer

    def _tcp(self, frame):
        if not self.socket:
            self.socket = socket.create_connection(self.address, WAIT)
            self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.socket.sendall(frame)
        end = time.monotonic() + WAIT
        while True:
            header = self._exactly(self.protocol.HEADER, end)
            answer = header + self._exactly(self.protocol.rest(header), end)
            if self.protocol.belongs(answer, frame):
                return answer  # otherwise it is the late answer to an earlier question

    def _until_complete(self, frame):
        """The protocol knows where an answer ends. Over HTTP it ends with the connection."""
        web = self.protocol.KIND == "http"
        end, data = time.monotonic() + WAIT, b""
        if web:
            self.close()
        if not self.socket:
            self.socket = socket.create_connection(self.address, WAIT)
            if self.trusted:
                self.socket = self.trusted.wrap_socket(self.socket, server_hostname=self.address[0])
        self.socket.sendall(frame)
        while web or not self.protocol.complete(data, frame):
            self._left(end)
            enough = not web and hasattr(self.protocol, "enough") and self.protocol.enough(data, frame)
            if enough:
                self.socket.settimeout(min(self.socket.gettimeout(), self.protocol.QUIET))
            try:
                part = self.socket.recv(65536)
            except TimeoutError:
                if enough:
                    break
                raise
            if not part and web:
                self.close()
                break
            data += part
            if not part or len(data) > MOST:
                raise ConnectionError()
        return data

    def _exactly(self, count, end):
        data = b""
        while len(data) < count:
            self._left(end)
            part = self.socket.recv(count - len(data))
            if not part:
                raise ConnectionError()
            data += part
        return data


class Inbox:
    """Receives what applications send by themselves, and hands it over when it is asked."""

    def __init__(self, address):
        """An OSError means that the address is in use."""
        self.received, self.lock = [], threading.Lock()
        self.server = _Receiver(address, _Request)
        self.server.inbox = self
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        self.thread.start()

    def __call__(self, frame):
        with self.lock:
            received, self.received = self.received, []
        if not received:
            raise TimeoutError()
        return json.dumps(received).encode()

    def keep(self, content):
        with self.lock:
            self.received = [*self.received[-KEPT:], content]

    def close(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()


class _Receiver(http.server.ThreadingHTTPServer):
    daemon_threads, block_on_close, allow_reuse_address = True, False, False


class _Request(http.server.BaseHTTPRequestHandler):
    timeout = WAIT

    def do_POST(self):
        size = self.headers.get("Content-Length", "")
        if self.path != otlp.PATH:
            return self._answer(404)
        if self.headers.get_content_type() != "application/json":
            return self._answer(415)
        if not size.isdecimal() or int(size) > MOST:
            return self._answer(413)
        try:
            content = json.loads(self.rfile.read(int(size)))
        except (ValueError, RecursionError):
            content = None
        if not otlp.fits(content):
            return self._answer(400)
        self.server.inbox.keep(content)
        return self._answer(200)

    def _answer(self, status):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *arguments):
        pass
