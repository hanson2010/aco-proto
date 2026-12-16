# Tasks

## 1. Simulation

- [x] 1.1 Add `rise` to the effects of faults; verify tests cover the rise, the return after the fault, a run that stops and goes on, and the rehearsal
- [x] 1.2 Add `silent` to the effects of faults; verify no readings, logs or traces come from a silent resource, also in the rehearsal
- [x] 1.3 Add `flight_updates` and `needs_updates`; verify the age stays 0 while a stalled feed has no updates due
- [x] 1.4 Add the operations `use_standby` and `use_main`; verify a broken standby has no effect and undoing brings the fault back
- [x] 1.5 Check all new fields on load; verify each faulty value is refused with the name of its file

## 2. Sample airport

- [x] 2.1 Add `STANDBY_FOR` and the three standby relations to the generator; verify `impact` and `causes` give the same results as before
- [x] 2.2 Add metrics and usual values for displays, access points and waiting updates; verify values of the earlier scenarios are unchanged
- [x] 2.3 Add the four scenarios and their faults; verify each is replayed identically with the same seed
- [x] 2.4 Refuse a scenario that needs a relation which is not loaded; verify the refusal names the command to load it

## 3. Actions

- [x] 3.1 Add the standby to runbooks that use it; verify tests cover one standby, none, one out of service and two
- [x] 3.2 Add both runbooks; verify tier, risk and number of approvals as in design.md, also at low flight load
- [x] 3.3 Add `repair` to runbooks and its work order after a verified recovery and after a failed rehearsal; verify both name the repair on site

## 4. Availability and output

- [x] 4.1 Add `data_age`, the message service and the distribution switches to the targets; verify 3 and 14 unavailable minutes, and unknown minutes while the pier is silent
- [x] 4.2 Shorten long lists of alerts and affected resources; verify 42 alerts in both languages, and all of them with `--json`

## 5. Whole chain

- [x] 5.1 Run all IT scenarios with unchanged `analysis.json` and 20 seeds each; verify the expected results in design.md
- [x] 5.2 Run both faults from message to review with a user and two admins; verify recovery is only verified when the age is normal, no update waits and all 20 devices send again
- [x] 5.3 Run both faults without any decision; verify incident, work order and escalation
- [x] 5.4 Check the preventive proposals of both reviews; verify they make sense in both languages
- [x] 5.5 Run the full load again; verify each step stays below 5 seconds
- [x] 5.6 Update the README; verify each command in it runs as written
