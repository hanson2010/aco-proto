"""What other areas and the command line may use: who may do what, and who is told about what."""
import json

from ..pkg import times
from ..pkg.errors import Refused, problem
from .store import Store

ROLES = ("viewer", "user", "admin")  # each may do all that the one before it may
VIEWS = ("business", "technical")
PRIORITIES = ("P0", "P1", "P2", "P3")
# What people do, and the least role for it.
RIGHTS = {"see": "viewer", "data": "user", "run": "user", "work": "user", "decide": "admin", "manage": "admin"}
USUAL = {"admin": PRIORITIES[:3], "user": PRIORITIES[:3], "viewer": ()}  # notified about, without a choice


class People:
    def __init__(self, database, create=False):
        self.store = Store(database, create=create)

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.close()

    def close(self):
        self.store.close()

    # --- rights

    def need(self, name, right, request, about=None):
        """The name of the person, if their role is enough. Otherwise the request is recorded and refused."""
        name = (name or "").strip()
        if not name:
            raise Refused(problem("refused.no_name"))
        people = self.store.people()
        if not people:
            raise Refused(problem("refused.no_people"))
        person = next((item for item in people if item["name"] == name), None)
        needed = RIGHTS[right]
        if person and ROLES.index(person["role"]) >= ROLES.index(needed):
            return name
        self.store.db.execute("INSERT INTO people_refusal (at, person, request, about) VALUES (?, ?, ?, ?)",
                              (times.stamp(times.utc_now()), name, request, None if about is None else str(about)))
        if person is None:
            raise Refused(problem("refused.no_role", person=name))
        able = [item["name"] for item in people if ROLES.index(item["role"]) >= ROLES.index(needed)]
        raise Refused(problem("refused.role", person=name, role=person["role"], needed=needed, people=", ".join(able)))

    def refusals(self):
        return [dict(row) for row in self.store.rows("SELECT * FROM people_refusal ORDER BY number")]

    # --- people

    def list(self):
        return [self._shown(item) for item in self.store.people()]

    def person(self, name):
        """Role, language, view and choice of a person with a role, or None."""
        found = self.store.person(name) if name else None
        return self._shown(found) if found and found["role"] else None

    def admins(self):
        return [item["name"] for item in self.store.people() if item["role"] == "admin"]

    @staticmethod
    def _shown(item):
        return {**{name: item[name] for name in ("name", "role", "language", "view")}, "choice": People._choice(item)}

    @staticmethod
    def _choice(item):
        """The priorities, services and systems that a person is notified about. Empty lists mean all."""
        choice = item["choice"]
        if choice is None:
            return {"priorities": list(USUAL[item["role"]]), "services": [], "systems": []}
        return {"services": [], "systems": [], **choice, "priorities": choice.get("priorities", list(USUAL["user"]))}

    def set_role(self, name, role, person):
        """Adds a person or changes the role. role None takes it away. The first person has to be an admin."""
        name = (name or "").strip()
        if not name:
            raise Refused(problem("refused.no_name"))
        if role not in (*ROLES, None):
            raise Refused(problem("refused.unknown_role", role=str(role)))
        if self.store.people():
            person = self.need(person, "manage", "person", name)
        elif role != "admin":
            raise Refused(problem("refused.no_people"))
        else:
            person = name
        now = times.stamp(times.utc_now())
        with self.store.change():
            found = self.store.person(name)
            if role is None and (found is None or found["role"] is None):
                raise Refused(problem("refused.unknown_person", person=name))
            if role != "admin" and self.admins() == [name]:
                raise Refused(problem("refused.last_admin", person=name))
            if found:
                self.store.update(name, role=role, changed_by=person, changed=now)
            else:
                self.store.db.execute("INSERT INTO people_person (name, role, changed_by, changed) VALUES (?, ?, ?, ?)",
                                      (name, role, person, now))

    def set_own(self, person, language=None, view=None):
        person = self.need(person, "see", "choices")
        values = {name: value for name, value in (("language", language), ("view", view)) if value is not None}
        if values:
            self.store.update(person, **values)

    def choose(self, person, priorities=None, services=None, systems=None):
        """What is None stays as it is. Services and systems have been checked by the caller."""
        person = self.need(person, "see", "choices")
        if any(item not in PRIORITIES for item in priorities or ()):
            raise Refused(problem("refused.unknown_priority", priorities=", ".join(priorities)))
        choice = self.store.person(person)["choice"] or {}
        choice |= {name: sorted(set(value)) for name, value in
                   (("priorities", priorities), ("services", services), ("systems", systems)) if value is not None}
        self.store.update(person, choice=json.dumps(choice))

    def reset(self, person):
        self.store.update(self.need(person, "see", "choices"), choice=None)

    # --- messages

    def fitting(self, priority, services, systems):
        """Names of those whose choice fits an incident."""
        found = []
        for item in self.store.people():
            choice = self._choice(item)
            if (priority in choice["priorities"] and (not choice["services"] or set(choice["services"]) & set(services))
                    and (not choice["systems"] or set(choice["systems"]) & set(systems))):
                found.append(item["name"])
        return found

    def send(self, names, run, reason, at, text, incident=None):
        """Sends a message once to each person, in their language. text: key and values. Returns the number sent."""
        content, sent = json.dumps(text, ensure_ascii=False), 0
        with self.store.change():
            for name in names:
                sent += self.store.db.execute(
                    "INSERT OR IGNORE INTO people_message (person, run, incident, reason, at, text, language)"
                    " VALUES (?, ?, ?, ?, ?, ?, (SELECT language FROM people_person WHERE name = ?1))",
                    (name, run, incident, reason, at, content)).rowcount
        return sent

    def messages(self, person, unread=True):
        person = self.need(person, "see", "messages")
        return [{**dict(row), "at": times.text(row["at"]), "text": json.loads(row["text"])} for row in self.store.rows(
            "SELECT * FROM people_message WHERE person = ? AND (read IS NULL OR ?) ORDER BY number",
            person, int(not unread))]

    def mark_read(self, person, numbers):
        with self.store.change():
            for number in numbers:
                self.store.db.execute("UPDATE people_message SET read = ? WHERE number = ? AND person = ?",
                                      (times.stamp(times.utc_now()), number, person))

    def sent(self, run=None, incident=None):
        """Every message of a run or incident: person and reason, for figures and records."""
        return [dict(row) for row in self.store.rows(
            "SELECT number, person, run, incident, reason, at FROM people_message WHERE (?1 IS NULL OR run = ?1)"
            " AND (?2 IS NULL OR incident = ?2) ORDER BY number", run, incident)]
