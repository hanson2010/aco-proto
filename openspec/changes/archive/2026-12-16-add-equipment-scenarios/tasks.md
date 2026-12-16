# Tasks

## 1. Sample airport

- [x] 1.1 Add `FEEDS`, `PART_OF`, the three lines and their standby relation; verify impact of CV-T3-003 and unchanged IT incidents
- [x] 1.2 Add the new readings of conveyors and sorters with their measuring points; verify the earlier readings are unchanged
- [x] 1.3 Add the escalator controller, its points and the readings of two escalators; verify they are read over BACnet/IP

## 2. Change to the standby line

- [x] 2.1 Let a line change in the simulation; verify the old line stops only after the standby runs, and keeps running if it does not
- [x] 2.2 Find a ready standby; verify each of the three reasons against it
- [x] 2.3 Add the runbook; verify exits, delayed bags and the missing replacement of the other line are shown
- [x] 2.4 Judge the goals of a runbook; verify each missed goal leads to the undo step
- [x] 2.5 End alerts of a line that was taken out of use; verify the incident closes, the repair work order stays, and a stop for other reasons ends no alert
- [x] 2.6 Suggest a quiet time in the work order; verify the text when none is known

## 3. Knowledge

- [x] 3.1 Add the covered light barrier to the jammed object; verify the order of failures in all conveyor scenarios
- [x] 3.2 Show earlier findings for the same model; verify another model is left out

## 4. Safety

- [x] 4.1 Add `safety_limit`; verify P0 at once at low flight load and the text of the work order
- [x] 4.2 Refuse operations on safety-critical resources; verify request and approval are refused and recorded

## 5. Scenarios

- [x] 5.1 Extend `conveyor-wear`; verify the loop up to the review in both modes
- [x] 5.2 Add the other five scenarios; verify the expected results
- [x] 5.3 Run each scenario with the seeds stated in design.md; verify all are as expected
- [x] 5.4 Run the other scenarios again; verify only the priority of conveyor incidents has changed

## 6. Completion

- [x] 6.1 Upgrade a database of the previous version; verify all records are kept
- [x] 6.2 Measure time and size of a week and the full load; verify they are stated in design.md
- [x] 6.3 Update README, `docs/architecture.md` and `docs/requirements/scenarios.md`; verify each command runs as written
