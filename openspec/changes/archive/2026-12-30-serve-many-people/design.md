## Context

The web server binds 127.0.0.1, accepts only the Host names 127.0.0.1 and localhost, and trusts the `X-ACO-Person`
header. A random key in the first page keeps other websites out. ACO uses only the Python standard library.

## Goals / Non-Goals

Goals: one ACO process on a server for several people, each signed in with a password and acting with their own role.
Non-goals: single sign-on, several ACO processes, TLS inside ACO, more than one active run.

## Decisions

1. **Two modes.** Without `--public`, nothing changes (tests and development keep working). With
   `--public https://aco.example.com`, the Host and Origin of every request must be that address; `--host` names the
   address to listen on (default 127.0.0.1, behind the front server).
2. **Passwords** are stored as scrypt hashes with a random salt (`hashlib.scrypt`), at least 10 characters.
   `aco password NAME` asks twice without showing it; `--one-time` prints a random one that must be changed at the first
   sign-in. Only someone with a shell on the server can run commands, and they act as any name with `--by`: shell
   access is admin access, as the README says.
3. **Sign-ins** are random 32-byte tokens; the database keeps only their hash, with the name, time and address. The
   cookie is HttpOnly, SameSite=Strict, Secure with an https address. They end on sign-out, after 12 hours without use,
   or when the password or role of the person changes.
4. **Requests.** In the server mode the person is the one signed in; `X-ACO-Person` is ignored. The page key stays as a
   second guard. Before the sign-in only the page files, the texts and the sign-in itself answer: not the list of
   people.
5. **Wrong passwords.** After 5 wrong ones in 15 minutes for a name or an address, sign-ins from them are refused for 15
   minutes. The address is the connecting one, or X-Forwarded-For only when the connection comes from 127.0.0.1.
6. **HTTPS** by a front server. With an http address ACO starts but warns that passwords cross the network readable.
   Answers add Strict-Transport-Security with an https address.

## Risks / Trade-offs

- One process: a restart ends the active run, as today. The service restarts ACO; the README says so.
- The video wall needs a sign-in too: a viewer account; the wall asks ACO every 2 seconds, so it is never idle.
- Commands on the server stay without passwords: the server has to be reached only by its admins.

## Open Questions

- Sign-in by an existing company sign-on (through the front server) instead of ACO's own passwords: later, if needed.
