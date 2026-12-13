# Tasks

## 1. Readings

- [x] 1.1 Add the metrics, measuring points and usual values; verify they are read through the points and cannot be written
- [x] 1.2 Let a safety limit state its own advice; verify escalators keep their text

## 2. Power

- [x] 2.1 Add `voltage-dip`; verify one incident with both domains and supply 1 first
- [x] 2.2 Join alerts of a resource that already has an active one in an open incident; verify the IT scenarios are unchanged
- [x] 2.3 Show reserve power with the time left; verify P0 below 10 minutes and messages to all admins
- [x] 2.4 Add the order of work; verify only types with an alert get a step
- [x] 2.5 Stop one conveyor only; verify the supply is not the first cause

## 3. Airfield lighting

- [x] 3.1 Add `lighting-insulation`; verify the decline, the time left and the suggested time between flights
- [x] 3.2 Let the insulation fall below its safety limit; verify P0 and a work order without a quiet time
- [x] 3.3 Add inspections; verify due, recorded and missed ones, and one message for each missed one

## 4. Boarding bridge

- [x] 4.1 Add `bridge-interlock` with its runbook; verify the work order, the affected flights and the advice in the airport view
- [x] 4.2 Ask ACO to act on the bridge; verify it is refused and recorded

## 5. Fire alarm

- [x] 5.1 Block actions in an area with an alarm; verify waiting, running, new and other areas' actions
- [x] 5.2 End the block only by an admin; verify the end of the signal alone is not enough
- [x] 5.3 Treat a silent panel as unknown; verify the messages and the two admins
- [x] 5.4 Add `fire-alarm`; verify the waiting change is withdrawn

## 6. Overheated battery

- [x] 6.1 Add fire alarm panels for the server rooms; verify an alarm there stops actions on IT systems
- [x] 6.2 Add `ups-battery-hot`; verify the work order before the alarm, P0 at the safety limit and the possible cause

## 7. Completion

- [x] 7.1 Run the checks named in design.md; verify their results and state them there
- [x] 7.2 Upgrade a database of the previous version; verify its records are kept
- [x] 7.3 Update README, `docs/architecture.md` and `docs/requirements/scenarios.md`; verify each command runs as written
