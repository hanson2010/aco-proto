# Proposal

## Why

Every run changes the database, and confirmed causes, preventive records and the mode influence later runs. To repeat a
demonstration from a clean start, people had to delete the database and enter and load everything again.

## What Changes

- Add `reset`: copy the database, then remove all runs and everything that came from them.

## Capabilities

### New Capabilities
- `reset`: back to the state before the first run

### Modified Capabilities

None.

## Impact

- **Code:** `aco/reset.py`, beside `__main__.py`, because it concerns the tables of all areas. Every table is listed there as
  removed or kept; a test fails when one is missing.
- **Records that only grow:** the records of incidents and actions cannot be changed otherwise. `reset` is the one exception,
  and the copy still has them.
- **Web interface:** it offers no reset, so that nobody removes everything with one click.
