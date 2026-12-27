"""Answers the browser. Only this computer can reach it, or with a public address the people who sign in, and only the
pages of ACO can ask for data."""
import hmac
import http.cookies
import ipaddress
import json
import os
import socket
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..pkg.errors import log_error

PAGES = Path(__file__).parent / "pages"
KINDS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".svg": "image/svg+xml"}
LARGEST = 100_000  # bytes of a request
LINGER_S = 2  # seconds in which the rest of a refused request is read away
SAFE = {"Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self';"
                                   " img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}


COOKIE = "aco_session"
LOCAL = ("127.0.0.1", "::1")


class Reply:
    """Data with another status than 200, or with a sign-in to keep in the browser: token, "" to forget it."""

    def __init__(self, data, status=200, cookie=None):
        self.data, self.status, self.cookie = data, status, cookie


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Elsewhere a stopped ACO would hold the port for a minute after the last request; on Windows two programs could share it
    allow_reuse_address = os.name != "nt"

    def __init__(self, port, key, answer, start, host="127.0.0.1", public=None):
        """answer: (change, name, values, asked) -> data, Reply, (file name, text) or None; start: facts for the first page.
        public: the address at which people reach ACO, such as https://aco.example.com; None: only this computer."""
        self.key, self.answer, self.public = key, answer, public
        self.files = {"/" + path.relative_to(PAGES).as_posix(): path for path in PAGES.rglob("*") if path.suffix in KINDS}
        self.first = (PAGES / "index.html").read_text(encoding="utf-8").replace(
            "{{start}}", json.dumps(start).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;"))
        if ":" in host:
            self.address_family = socket.AF_INET6
        super().__init__((host, port), Handler)
        if public:
            self.address, self.hosts = public.url, {public.host}
            self.origins = {public.url}
        else:
            self.address = f"http://127.0.0.1:{self.server_port}"
            self.hosts = {f"{name}:{self.server_port}" for name in ("127.0.0.1", "localhost")}
            self.origins = {f"http://{name}" for name in self.hosts}

    def close(self):
        self.server_close()

    def handle_error(self, request, address):
        log_error(f"request from {address[0]}")


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version = "ACO", "", "HTTP/1.1"
    timeout = 30

    def log_message(self, *values):
        pass

    def do_GET(self):
        self._handle(False)

    def do_POST(self):
        self._handle(True)

    def _handle(self, change):
        try:
            self._respond(change)
        except (ConnectionError, TimeoutError):
            self.close_connection = True  # the browser has gone

    def _respond(self, change):
        body = self._body()
        if body is None:
            self._send(413, "")
            return self._linger()
        # Another name for this computer or a page of another website must not get through.
        origin = self.headers.get("Origin")
        if (self.headers.get("Host") or "").lower() not in self.server.hosts or \
                origin is not None and origin.lower() not in self.server.origins:
            return self._send(403, "")
        path, _, query = self.path.partition("?")
        if not path.startswith("/api/"):
            return self._file(path) if not change else self._send(405, "")
        if not hmac.compare_digest(self.headers.get("X-ACO-Key", "").encode(), self.server.key.encode()):
            return self._send(403, "")
        try:
            values = json.loads(body) if change else \
                {name: found if name == "arguments" else found[-1]
                 for name, found in urllib.parse.parse_qs(query, keep_blank_values=True).items()}
            if not isinstance(values, dict):
                raise ValueError
        except ValueError:
            return self._send(400, "")
        try:
            found = self.server.answer(change, path.removeprefix("/api/"), values, self._asked())
        except Exception as error:
            log_error(f"{self.command} {path}")
            return self._json(500, {"refused": [f"{type(error).__name__}: {error}"]})
        if isinstance(found, Reply):
            return self._json(found.status, found.data, self._cookie(found.cookie))
        if isinstance(found, tuple):
            name, text = found
            return self._send(200, text, KINDS[".html"], {"Content-Disposition": f'attachment; filename="{name}"'})
        return self._json(404, {"refused": ["404"]}) if found is None else self._json(200, found)

    def _asked(self):
        """Who asks: the name that the page sends, the sign-in kept by the browser, the address, and the language."""
        token = None
        try:
            token = http.cookies.SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        except http.cookies.CookieError:
            pass
        return {"person": urllib.parse.unquote(self.headers.get("X-ACO-Person", "")), "token": token and token.value,
                "address": self._address(), "language": self.headers.get("X-ACO-Language")}

    def _address(self):
        """The address of the browser. Behind a front server on this computer, the last one that it added."""
        address = self.client_address[0].removeprefix("::ffff:")
        forwarded = self.headers.get("X-Forwarded-For")
        if address in LOCAL and forwarded:
            try:
                return str(ipaddress.ip_address(forwarded.split(",")[-1].strip()))
            except ValueError:
                pass
        return address

    def _cookie(self, token):
        if token is None:
            return {}
        secure = "; Secure" if self.server.address.startswith("https://") else ""
        age = "" if token else "; Max-Age=0"
        return {"Set-Cookie": f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict{secure}{age}"}

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= LARGEST or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            return None
        return self.rfile.read(length)

    def _linger(self):
        """Reads away the body that was not read, for a short time, so that the answer is not lost when the connection closes.

        Windows resets a connection that is closed with unread data, and the reset can arrive before the answer is read."""
        try:
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(LINGER_S)
            read = 0
            while read < LARGEST * 4 and (part := self.connection.recv(65536)):
                read += len(part)
        except OSError:
            pass

    def _file(self, path):
        if path in ("/", "/index.html"):
            return self._send(200, self.server.first, KINDS[".html"])
        found = self.server.files.get(path)
        if found is None:
            return self._send(404, "")
        kept = {"Cache-Control": "max-age=86400"} if path.startswith("/vendor/") else {}
        return self._send(200, found.read_bytes(), KINDS[found.suffix], kept)

    def _json(self, status, content, more=()):
        self._send(status, json.dumps(content, ensure_ascii=False, separators=(",", ":")), "application/json; charset=utf-8", more)

    def _send(self, status, content, kind="text/plain; charset=utf-8", more=()):
        content = content.encode() if isinstance(content, str) else content
        self.send_response(status)
        strict = {"Strict-Transport-Security": "max-age=31536000"} if self.server.address.startswith("https://") else {}
        for name, value in {**SAFE, **strict, "Content-Type": kind, "Content-Length": len(content), **dict(more)}.items():
            self.send_header(name, str(value))
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(content)
