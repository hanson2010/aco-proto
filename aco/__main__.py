"""Puts the areas together and runs one command: python -m aco"""
import argparse
import contextlib
import io
import sys
import threading
from pathlib import Path

from . import reset
from .actions import commands as actions
from .assistant import commands as assistant
from .collection import commands as collection
from .graph import commands as graph
from .incidents import commands as incidents
from .pkg import cli, i18n, settings
from .pkg.errors import Refused, problem
from .people import commands as people
from .people.service import People
from .reviews import commands as reviews
from .signals import commands as signals
from .simulation import commands as simulation
from .web import commands as web


def build_parser(t, locales):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--lang", metavar="LANGUAGE", default=argparse.SUPPRESS, help=t("help.option_lang"))
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help=t("help.option_json"))
    parser = argparse.ArgumentParser(prog="aco", description=t("help.description"), parents=[common])
    commands = parser.add_subparsers(title=t("help.commands"), metavar="COMMAND", required=True)

    own = {}
    for name, run in (("lang", run_lang), ("me", run_me)):
        own[name] = commands.add_parser(name, help=t(f"help.{name}"), description=t(f"help.{name}"), parents=[common])
        own[name].add_argument("--db", metavar="FILE", default=cli.DATABASE, help=t("help.option_db"))
        own[name].set_defaults(run=lambda options, screen, run=run: run(options, screen, locales), own=True)
    own["lang"].add_argument("tag", metavar="LANGUAGE", nargs="?", help=t("help.lang_tag"))
    own["me"].add_argument("name", metavar="NAME", nargs="?", help=t("help.me_name"))
    for area in (people, graph, simulation, incidents, actions, reviews, assistant, signals, collection, reset):
        area.add_commands(commands, common, t)
    web.add_commands(commands, common, t, lambda *values, **named: execute(*values, locales=locales, **named))
    return parser


PARSING = threading.Lock()  # argparse takes its texts from one place, see cli.argparse_in


def execute(arguments, person, language, database, catalogue, as_json=False, locales=i18n.LOCALES):
    """Runs one command for the web interface. Returns (level, text) of every line, or the data.

    Person and place are given here and cannot be changed by the arguments."""
    t, screen = i18n.Translator(language, locales), None
    with PARSING, cli.argparse_in(t):
        parser = build_parser(t, locales)
        try:
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                options = parser.parse_args(arguments)
        except SystemExit:
            raise Refused(problem("refused.bad_command", command=" ".join(arguments))) from None
    if getattr(options, "own", False) or getattr(options, "export", None):
        raise Refused(problem("refused.bad_command", command=" ".join(arguments)))
    options.db, options.catalogue, options.by = database, catalogue, person
    enter(options, t, locales, True)
    screen = cli.Lines(t, as_json)
    options.run(options, screen)
    return screen.found


def run_lang(options, screen, locales):
    if options.tag:
        tag = i18n.choose(wish=options.tag, locales=locales)
        settings.save(language=tag)
        screen.t = i18n.Translator(tag, locales)
        name = settings.read().get("person")
        if name and Path(options.db).exists():
            with People(options.db) as found:
                if found.person(name):
                    found.set_own(name, language=tag)
    t = screen.t
    if screen.as_json:
        screen.data({"language": t.tag, "offered": i18n.offered(locales)})
        return
    screen.text("lang.saved" if options.tag else "lang.current", name=t.language.meta["name"], tag=t.tag)
    if not options.tag:
        screen.text("lang.offered", languages=", ".join(i18n.offered(locales)))


def run_me(options, screen, locales):
    name = (options.name or "").strip()
    if name:
        if Path(options.db).exists():
            with People(options.db) as found:
                if found.list() and not found.person(name):
                    raise Refused(problem("refused.no_role", person=name))
        settings.save(person=name)
    name = name or settings.read().get("person")
    if screen.as_json:
        screen.data({"person": name})
    elif name:
        screen.text("people.me", name=name)
    else:
        screen.text("people.nobody")


def enter(options, t, locales, wish):
    """Nobody without a role gets further. Returns the texts in the language of the person."""
    options.by = (options.by or settings.read().get("person") or "").strip()
    first = getattr(options, "role", None) == "admin" and options.run_name == "person"
    if not Path(options.db).exists():
        if first:
            options.by = options.by or options.name
            return t
        raise Refused(problem("refused.no_database", file=str(options.db)))
    with People(options.db) as found:
        if not found.list() and first:
            return t
        if not options.by:
            raise Refused(problem("refused.no_person" if found.list() else "refused.no_people"))
        options.by = found.need(options.by, "see", options.run_name)
        language = found.person(options.by)["language"]
    return t if wish else t.in_language(language)


def main(arguments=None, locales=i18n.LOCALES):
    arguments = sys.argv[1:] if arguments is None else arguments
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # Windows may start with an encoding without Chinese

    saved, system = settings.read().get("language"), i18n.system_language()
    tag = i18n.choose(saved=saved, system=system, locales=locales)
    wish = cli.wished_language(arguments)
    try:
        t = i18n.Translator(i18n.choose(wish=wish, locales=locales) if wish else tag, locales)
    except Refused as refusal:
        cli.Screen(i18n.Translator(tag, locales), sys.stderr).refused(refusal.problems)
        return 2
    with cli.argparse_in(t):
        options = build_parser(t, locales).parse_args(arguments)
    as_json = getattr(options, "json", False)
    try:
        if not getattr(options, "own", False):
            t = enter(options, t, locales, wish)
        options.run(options, cli.Screen(t, sys.stdout, as_json))
    except Refused as refusal:
        cli.Screen(t, sys.stdout if as_json else sys.stderr, as_json).refused(refusal.problems)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
