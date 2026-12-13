"""Connections to controllers over the network. Every request and answer is one frame of the protocol."""
import contextlib
import socket
import time

from .answers import BadAnswer
from .tables import network_address

WAIT = 2.0  # seconds for an answer


class Network:
    """Connects when the first frame is sent, and again after a failure."""

    def __init__(self, table, protocol):
        self.address, self.protocol, self.socket = network_address(table["address"]), protocol, None

    def __call__(self, frame):
        """The answer to a frame. An OSError means that there is none."""
        try:
            if self.protocol.KIND == "udp":
                return self._udp(frame)
            return self._tcp(frame)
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

    def _exactly(self, count, end):
        data = b""
        while len(data) < count:
            self._left(end)
            part = self.socket.recv(count - len(data))
            if not part:
                raise ConnectionError()
            data += part
        return data
