# Tasks

## 1. Power

- [x] 1.1 Correct the sample circuits and add `load_share`; verify its value against a calculation by hand
- [x] 1.2 Calculate the load of the next 60 minutes; verify it rises before the reading does, and that old flight data gives none
- [x] 1.3 Give advice before the limit; verify one message, the named loads, and that safety-critical loads are not named
- [x] 1.4 Open an incident when the limit is exceeded; verify it

## 2. Analysis

- [x] 2.1 Link findings to the flight peak; verify a failure during a peak is not linked
- [x] 2.2 Treat a changed cause as degraded; verify the undo is proposed and the demand is shown
- [x] 2.3 Open a second incident for a second cause; verify one fault alone still gives one incident

## 3. Scenarios

- [x] 3.1 Add `flight-peak`; verify no undo and no restart is proposed
- [x] 3.2 Add `flight-peak-change`; verify database and change are named and the other findings stay linked to the peak
- [x] 3.3 Add `flight-peak-unrelated`; verify no incident names the change
- [x] 3.4 Show gates and staff in the airport view and capacity in the technical view; verify both languages

## 4. Completion

- [x] 4.1 Run the checks named in design.md; verify their results and state them there
- [x] 4.2 Upgrade a database of the previous version; verify its records are kept
- [x] 4.3 Update README, `docs/architecture.md` and `docs/requirements/scenarios.md`; verify each command runs as written
