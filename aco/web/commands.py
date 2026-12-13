"""The command that starts the web interface."""
from ..pkg import cli
from ..pkg.errors import Refused, problem
from .service import Web


def add_commands(commands, common, t, execute):
    """execute: runs one command for a person and returns its result, see __main__."""
    added = cli.add_command(commands, common, t, "serve", lambda options, screen: serve(options, screen, execute))
    added.add_argument("--port", metavar="NUMBER", type=int, default=8080, help=t("help.serve_port"))


def serve(options, screen, execute):
    """Until somebody stops it."""
    if not 0 <= options.port < 65536:
        raise Refused(problem("refused.bad_port"))
    with Web(options.db, options.catalogue, execute, options.by, screen.t, options.port) as web:
        if screen.as_json:
            screen.data({"address": web.address})
        else:
            screen.text("web.started", address=web.address)
            screen.text("web.started_open")
        screen.out.flush()
        web.run()
