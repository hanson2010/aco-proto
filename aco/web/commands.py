"""The command that starts the web interface, and with --watch starts it again when the code of ACO changes."""
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from ..pkg import cli
from ..pkg.errors import Refused, problem
from .service import Web, public_address

CODE = Path(__file__).parents[1]  # the aco package
WATCHED = "ACO_WATCHED"  # set for a server that --watch started: it stops when its input ends
STOP_S = 10  # how long a server may take to stop before it is ended


def add_commands(commands, common, t, execute):
    """execute: runs one command for a person and returns its result, see __main__."""
    added = cli.add_command(commands, common, t, "serve", lambda options, screen: serve(options, screen, execute))
    added.add_argument("--port", metavar="NUMBER", type=int, default=8080, help=t("help.serve_port"))
    added.add_argument("--watch", action="store_true", help=t("help.serve_watch"))
    added.add_argument("--public", metavar="URL", help=t("help.serve_public"))
    added.add_argument("--host", metavar="ADDRESS", default="127.0.0.1", help=t("help.serve_host"))


def serve(options, screen, execute):
    """Until somebody stops it."""
    if not 0 <= options.port < 65536:
        raise Refused(problem("refused.bad_port"))
    if options.watch:
        return watch(options, screen)
    public = options.public and public_address(options.public)
    with Web(options.db, options.catalogue, execute, options.by, screen.t, options.port, options.host, public) as web:
        if screen.as_json:
            screen.data({"address": web.address})
        else:
            screen.text("web.started", address=web.address)
            if not public:
                screen.text("web.started_open")
            else:
                screen.text("web.started_public", listen=f"{options.host}:{web.server.server_port}")
                if public.url.startswith("http://"):
                    screen.text("web.started_http")
        screen.out.flush()
        if os.environ.get(WATCHED):
            threading.Thread(target=_stop_when_input_ends, args=(web,), daemon=True).start()
        web.run()


def _stop_when_input_ends(web):
    sys.stdin.read()
    web.server.shutdown()


def watch(options, screen):
    """Runs the server in a process of its own, and starts it again when Python code, the texts or the page files change.
    Changed scripts and styles need no new start: the browser reads them again when the page is reloaded."""
    port = options.port or _free_port()
    command = [sys.executable, "-m", "aco", *[word for word in sys.argv[1:] if word != "--watch"], "--port", str(port)]
    screen.text("web.watching")
    screen.out.flush()
    seen, server = _code(), _start(command)
    try:
        while True:
            time.sleep(1)
            now = _code()
            if now == seen:
                continue
            time.sleep(0.5)  # an editor may write several files
            seen = _code()
            screen.text("web.watch_restart")
            screen.out.flush()
            _stop(server)
            server = _start(command)
    except KeyboardInterrupt:  # the server has the same console and stops by itself
        pass
    finally:
        _stop(server)


def _code():
    """When each watched file last changed; the page files count by name only."""
    found = {path: path.stat().st_mtime for path in CODE.rglob("*.py") if "__pycache__" not in path.parts}
    found |= {path: path.stat().st_mtime for path in (CODE / "locales").glob("*.json")}
    pages = CODE / "web" / "pages"
    found[pages / "index.html"] = (pages / "index.html").stat().st_mtime
    found["pages"] = tuple(sorted(str(path) for path in pages.rglob("*") if path.is_file()))
    return found


def _start(command):
    return subprocess.Popen(command, stdin=subprocess.PIPE, env={**os.environ, WATCHED: "1"})


def _stop(server):
    if server.poll() is None:
        try:
            server.stdin.close()
            server.wait(STOP_S)
        except (OSError, subprocess.TimeoutExpired):
            server.kill()
            server.wait()


def _free_port():
    with socket.socket() as found:
        found.bind(("127.0.0.1", 0))
        return found.getsockname()[1]
