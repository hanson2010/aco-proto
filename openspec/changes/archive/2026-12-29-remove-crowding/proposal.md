## Why

Without people counters, a crowding warning only repeats the flight plan and cannot be checked. Managing crowds is the
work of terminal operations, not of the maintenance of IT and MEC equipment.

## What Changes

- Crowding advice, its messages, the command `areas` and postponing maintenance until a crowd has gone are gone.
- Terminal areas no longer stand under limits, near limits and on the video wall.
- The estimate of people from the flights stays for cooling. A flight peak links overloads and power circuits.

## Impact

- `catalogue/crowding.json`, `aco/incidents`, `aco/signals/passengers.py`, `aco/simulation`, `aco/web`, texts, docs.
- Records of earlier runs stay in the database. Maintenance that waited for a crowd counts at its announced time.
