"""What other areas and the command line may use: who may do what, who signs in, and who is told about what."""
import hashlib
import hmac
import json
import re
import secrets
import shlex
import time

from ..pkg import times
from ..pkg.errors import Refused, problem
from .store import Store

ROLES = ("viewer", "duty-manager", "engineer", "supervisor", "admin")  # documents name the first of them that may read
LISTED = ("admin", "duty-manager", "supervisor", "engineer", "viewer")  # as people see them: the highest first
VIEWS = ("business", "technical")
PRIORITIES = ("P0", "P1", "P2", "P3")
# What each role may do. An admin may do all of it, looks after people, data and settings, and is told
# of nothing in operations without choosing so. A viewer only looks.
# site: the work of engineers; run: simulated runs; go_on: letting a waiting run go on.
RIGHTS = {"viewer": ("see",), "duty-manager": ("see",), "engineer": ("see", "site", "go_on"),
          "supervisor": ("see", "site", "work", "decide", "run", "go_on"), "admin": ("see", "site", "work", "decide", "run", "go_on", "data", "manage")}
ESCALATED = ("site", "work", "decide", "go_on")  # what a duty manager may do about what was escalated to them
HOLDER = {"see": "viewer", "site": "engineer", "work": "supervisor", "decide": "supervisor", "run": "supervisor",
          "go_on": "engineer", "data": "admin", "manage": "admin"}  # the role that a refusal names
USUAL = {"supervisor": PRIORITIES[:3], "engineer": PRIORITIES[:3], "admin": (), "duty-manager": (), "viewer": ()}  # notified about, without a choice
SHORTEST, LONGEST = 10, 200  # characters of a password
IDLE_S = 12 * 3600  # a sign-in ends after so long without use
TRIES, WAIT_S = 5, 15 * 60  # wrong passwords within WAIT_S for a name or an address stop sign-ins from them for WAIT_S
ACO = type("Itself", (str,), {})("ACO")  # ACO as the one who asks the LLM. Compared by identity: no name that somebody types is it
OWN_RIGHTS = ("see", "work")  # what it may ask for; it sees what a viewer sees, as everyone reads the answer
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}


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

    def need(self, name, right, request, about=None, escalated=None):
        """The name of the person, if their role is enough. Otherwise the request is recorded and refused.

        escalated: whether this was escalated to the duty manager; None for what never is."""
        if name is ACO and right in OWN_RIGHTS:
            return name
        name = (name or "").strip()
        if not name:
            raise Refused(problem("refused.no_name"))
        people = self.store.people()
        if not people:
            raise Refused(problem("refused.no_people"))
        person = next((item for item in people if item["name"] == name), None)
        if person and (right in RIGHTS[person["role"]] or escalated and person["role"] == "duty-manager" and right in ESCALATED):
            return name
        self.store.db.execute("INSERT INTO people_refusal (at, person, request, about) VALUES (?, ?, ?, ?)",
                              (times.stamp(times.utc_now()), name, request, None if about is None else str(about)))
        if person is None:
            raise Refused(self.without_role(name))
        if escalated is False and person["role"] == "duty-manager":
            raise Refused(problem("refused.not_escalated", person=name))
        raise Refused(problem("refused.role", person=name, role=person["role"], needed=HOLDER[right], people=", ".join(self.able(right)) or "–"))

    def without_role(self, name):
        """The problem, with the command that an admin can run about it."""
        admins = self.admins()
        return problem("refused.no_role", person=name, admins=", ".join(admins), command=f"aco person {shlex.quote(name)} --role ROLE --by {shlex.quote(admins[0])}")

    def able(self, right, escalated=False):
        """The names of those whose role has this right. escalated: with the duty managers, who then may do it too."""
        return [item["name"] for item in self.store.people()
                if right in RIGHTS[item["role"]] or escalated and item["role"] == "duty-manager"]

    def told(self, right):
        """Who hears of work that needs this right: as able, without the admins."""
        return [name for name in self.able(right) if name not in self.admins()]

    def holding(self, role):
        return [item["name"] for item in self.store.people() if item["role"] == role]

    def refusals(self):
        return [dict(row) for row in self.store.rows("SELECT * FROM people_refusal ORDER BY number")]

    # --- people

    def list(self):
        """Everyone with a role by name, as people sort: Engineer 2 before Engineer 10, large and small letters alike."""
        def order(item):
            return [(not part.isdecimal(), int(part) if part.isdecimal() else part.casefold()) for part in re.split(r"(\d+)", item["name"]) if part]
        return [self._shown(item) for item in sorted(self.store.people(), key=order)]

    def person(self, name):
        """Role, language, view and choice of a person with a role, or None."""
        if name is ACO:
            return {"name": str(name), "role": ROLES[0], "language": None, "view": None}
        found = self.store.person(name) if name else None
        return self._shown(found) if found and found["role"] else None

    def admins(self):
        return self.holding("admin")

    @staticmethod
    def _shown(item):
        return {**{name: item[name] for name in ("name", "role", "language", "view", "password_set")}, "choice": People._choice(item)}

    @staticmethod
    def _choice(item):
        """The priorities, services and systems that a person is notified about. Empty lists mean all."""
        choice = item["choice"]
        if choice is None:
            return {"priorities": list(USUAL[item["role"]]), "services": [], "systems": []}
        return {"services": [], "systems": [], **choice, "priorities": choice.get("priorities", list(USUAL["supervisor"]))}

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
                self._end_sessions(name)  # the new role counts from the next sign-in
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

    # --- passwords and sign-ins, for ACO on a server

    def set_password(self, name, password, person, one_time=False):
        """Sets the password of a person and ends their sign-ins. Their own, or anyone's by an admin. one_time: it has to
        be changed at the next sign-in."""
        name = (name or "").strip()
        self.need(person, "see" if person == name else "manage", "password", name)
        if not any(item["name"] == name for item in self.store.people()):
            raise Refused(problem("refused.unknown_person", person=name))
        if not SHORTEST <= len(password or "") <= LONGEST:
            raise Refused(problem("refused.password_length", least=SHORTEST, most=LONGEST))
        with self.store.change():
            self.store.update(name, password=_hash(password), must_change=int(one_time))
            self._end_sessions(name)

    def reset_password(self, name, person):
        """An admin gives a person a one-time password, which is returned once."""
        password = secrets.token_urlsafe(9)  # 12 characters
        self.need(person, "manage", "password", name)
        self.set_password(name, password, person, one_time=True)
        return password

    def change_password(self, person, old, new, address):
        """A signed-in person chooses a new password. Returns a new sign-in for them, as the others end."""
        if not _right(old or "", self.store.password(person)):
            raise Refused(problem("refused.password_wrong"))
        self.set_password(person, new, person)
        return self._start_session(person, address)

    def sign_in(self, name, password, address):
        """A token for the person, if name and password are right and not too many were wrong lately."""
        name, now = (name or "").strip(), int(time.time())
        wrong = self.store.rows("SELECT count(*) AS n FROM people_signin WHERE ok = 0 AND at > ? AND (name = ? OR address = ?)",
                                now - WAIT_S, name, address)[0]["n"]
        if wrong >= TRIES:
            self._signed(name, address, False)
            raise Refused(problem("refused.signin_wait", minutes=WAIT_S // 60))
        if not _right(password or "", self.store.password(name)):
            self._signed(name, address, False)
            raise Refused(problem("refused.signin_wrong"))
        self._signed(name, address, True)
        return self._start_session(name, address)

    def session(self, token):
        """The name and must_change of the person of a sign-in, or None when it has ended."""
        if not token:
            return None
        now, key = int(time.time()), _token_hash(token)
        found = self.store.rows("SELECT s.person, p.must_change FROM people_session s JOIN people_person p ON p.name = s.person"
                                " WHERE s.token = ? AND s.used > ? AND p.role IS NOT NULL", key, now - IDLE_S)
        if not found:
            return None
        if now - self.store.rows("SELECT used FROM people_session WHERE token = ?", key)[0]["used"] > 60:  # not at every request
            self.store.db.execute("UPDATE people_session SET used = ? WHERE token = ?", (now, key))
        return {"person": found[0]["person"], "must_change": bool(found[0]["must_change"])}

    def sign_out(self, token):
        if token:
            self.store.db.execute("DELETE FROM people_session WHERE token = ?", (_token_hash(token),))

    def _start_session(self, name, address):
        token, now = secrets.token_urlsafe(32), int(time.time())
        with self.store.change():
            self.store.db.execute("DELETE FROM people_session WHERE used <= ?", (now - IDLE_S,))
            self.store.db.execute("INSERT INTO people_session VALUES (?, ?, ?, ?, ?)", (_token_hash(token), name, address, now, now))
        return token

    def _end_sessions(self, name):
        self.store.db.execute("DELETE FROM people_session WHERE person = ?", (name,))

    def _signed(self, name, address, ok):
        self.store.db.execute("INSERT INTO people_signin (at, name, address, ok) VALUES (?, ?, ?, ?)",
                              (int(time.time()), name[:LONGEST], address, int(ok)))

    def signins(self):
        """Every sign-in and refused one, newest first."""
        return [dict(row) for row in self.store.rows("SELECT * FROM people_signin ORDER BY number DESC")]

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


def _hash(password):
    salt = secrets.token_bytes(16)
    found = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${found.hex()}"


def _right(password, stored):
    """Whether a password fits its hash. Without a hash one is made all the same, so that the time tells nothing."""
    try:
        _, n, r, p, salt, wanted = (stored or "").split("$")
        found = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), dklen=32, n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(found.hex(), wanted)
    except ValueError:
        hashlib.scrypt(password.encode(), salt=b"0" * 16, dklen=32, **SCRYPT)
        return False


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()
