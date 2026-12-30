"""Commands of the people area."""
import getpass
import sys

from ..pkg import cli
from ..pkg.errors import Refused, problem
from .service import LISTED, People


def add_commands(commands, common, t):
    def command(name, run, create=False):
        def start(options, screen):
            screen.zone = cli.airport_zone(options.catalogue)
            with People(options.db, create=create) as people:
                run(people, options, screen)
        return cli.add_command(commands, common, t, name, start)

    command("people", people_list)
    added = command("person", person, create=True)
    added.add_argument("name", metavar="NAME", help=t("help.person_name"))
    what = added.add_mutually_exclusive_group(required=True)
    what.add_argument("--role", choices=LISTED, help=t("help.person_role"))
    what.add_argument("--remove", action="store_true", help=t("help.person_remove"))
    added = command("password", password)
    added.add_argument("name", metavar="NAME", help=t("help.password_name"))
    added.add_argument("--one-time", action="store_true", help=t("help.password_one_time"))
    command("refusals", refusals)
    command("messages", messages).add_argument("--all", action="store_true", help=t("help.messages_all"))


def people_list(people, options, screen):
    found = people.list()
    if screen.as_json:
        screen.data(found)
        return
    for item in found:
        screen.text("people.line", name=item["name"], role=screen.t(f"people.role_{item['role']}"))


def person(people, options, screen):
    people.set_role(options.name, options.role, options.by)
    if screen.as_json:
        screen.data({"person": options.name, "role": options.role})
    elif options.role:
        screen.text("people.saved", name=options.name, role=screen.t(f"people.role_{options.role}"))
    else:
        screen.text("people.removed", name=options.name)


def password(people, options, screen):
    """Asks twice without showing it; from a pipe it reads one line. --one-time makes a random one to pass on."""
    if options.one_time:
        found = people.reset_password(options.name, options.by)
        return screen.data({"person": options.name, "password": found}) if screen.as_json else \
            screen.text("people.password_one_time", name=options.name, password=found)
    if sys.stdin.isatty():
        given = getpass.getpass(screen.t("people.password_ask", name=options.name) + " ")
        if getpass.getpass(screen.t("people.password_again") + " ") != given:
            raise Refused(problem("refused.password_differ"))
    else:
        given = sys.stdin.readline().rstrip("\r\n")
    people.set_password(options.name, given, options.by)
    return screen.data({"person": options.name}) if screen.as_json else screen.text("people.password_saved", name=options.name)


def message_text(t, text):
    """Each value can be a text, a number, or a list of names in several languages."""
    key, values = text
    return t(key, **{name: ", ".join(map(t.content, value)) or "–" if isinstance(value, list) else value
                     for name, value in values.items()})


def messages(people, options, screen):
    """Each message is shown in the language that its person had when it was sent."""
    found = people.messages(options.by, unread=not options.all)
    if screen.as_json:
        screen.data(found)
    else:
        for item in found:
            t = screen.t.in_language(item["language"])
            screen.line(t("people.message", time=screen.time(item["at"]), run=item["run"],
                          text=message_text(t, item["text"])))
        if not found:
            screen.text("people.no_messages")
    people.mark_read(options.by, [item["number"] for item in found if item["read"] is None])


def refusals(people, options, screen):
    found = people.refusals()
    if screen.as_json:
        screen.data(found)
        return
    for item in found:
        screen.text("people.refusal", time=screen.time(item["at"]), person=item["person"], request=item["request"],
                    about=item["about"] or "–")
    if not found:
        screen.text("people.no_refusals")
