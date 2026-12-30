## Why

ACO answers only on 127.0.0.1, and everybody chooses a name at the top right without a password. To run it on a server
for several people, it has to be reachable by its own address, know who signs in, and keep the roles meaningful.

## What Changes

- `aco serve --public URL` starts the server mode: ACO accepts requests addressed to that URL, and every page needs a
  sign-in. Without `--public`, `aco serve` stays as it is, on this computer only and without passwords.
- People sign in with their name and a password. A password is set with `aco password NAME` on the server, changed by
  its owner on the settings page, and reset by an admin, who gets a one-time password to pass on.
- A sign-in lasts until sign-out, 12 hours without use, or a change of the password or the role.
- Repeated wrong passwords stop sign-ins for that name and address for 15 minutes; refused sign-ins are recorded.
- In the server mode the person comes from the sign-in, never from the page; the name at the top right becomes "signed in
  as NAME" with "Sign out".
- HTTPS comes from a front server (Caddy or nginx) in front of ACO; the README shows a short example and a service that
  starts ACO again after a restart.

## Impact

- `aco/web/server.py`, `aco/web/service.py`, `aco/web/commands.py`, `aco/people` (passwords, sign-ins), the sign-in page
  and the header in `aco/web/pages`, texts, README, tests.
- Data: new columns or tables for password hashes and sign-ins; older databases get them on the first start.
