# Tasks

## 1. People

- [x] 1.1 Password hashes and sign-ins in the people store, added to older databases
- [x] 1.2 Set, check, change and reset passwords; one-time passwords; `aco password NAME`
- [x] 1.3 Sign-ins: start, find, end on sign-out, 12 hours unused, password or role change
- [x] 1.4 Wrong passwords: limit by name and address, recorded

## 2. Web server

- [x] 2.1 `--public URL` and `--host`; Host and Origin checked against the public address
- [x] 2.2 Sign-in, sign-out and password answers; the cookie; the person from the sign-in only
- [x] 2.3 Nothing but files, texts and sign-in before signing in; HSTS with https; warning with http

## 3. Pages

- [x] 3.1 Sign-in page, also for a one-time password that must be changed, and with the first commands while nobody can sign in
- [x] 3.2 Header: signed in as NAME, Sign out, instead of the choice of a name in the server mode
- [x] 3.3 Settings: change own password; admins reset another's
- [x] 3.4 Texts in English and Chinese

## 4. Tests and README

- [x] 4.1 Tests: other host, no sign-in, right and wrong password, name sent by the page, end of sign-ins, guessing, reset
- [x] 4.2 One browser check of the server mode (by hand: sign-in, one-time password, sign-out, reset buttons)
- [x] 4.3 README: running on a server, a Caddy example, a service, and what stays unprotected
