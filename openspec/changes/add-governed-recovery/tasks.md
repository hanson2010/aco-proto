# Tasks

## 1. Base

- [x] 1.1 Bring older databases up to date when they are opened; verify a test opens a database of the present version, keeps its incidents, and changes nothing when a step fails
- [x] 1.2 Add `actions` and `reviews` to the order of the areas; verify the import test fails when `actions` uses `simulation`
- [x] 1.3 Make simulated values depend only on seed, point and time; verify both scenarios give the expected result with 20 seeds each, and renew the saved outputs
- [x] 1.4 Add setting, earlier and new value to change events; verify tests cover a change with and without them and a faulty one

## 2. Runs that wait

- [x] 2.1 Save and restore the counts of a run; verify a run stopped at several minutes and opened again gives the same incident as an uninterrupted one
- [x] 2.2 Add the state `waiting` and `continue`; verify tests cover both reasons to wait, `--minutes`, a run that is not waiting, and no waiting in advice-only mode
- [x] 2.3 Add operations that end a fault and bring it back; verify tests cover the delays, a wrong target, a planned end of the fault and the change event
- [x] 2.4 Add the site with rehearsal; verify a rehearsal stores no reading and event, and does not know later events of the scenario

## 3. Proposals

- [x] 3.1 Add runbook files with checks on load; verify tests refuse a runbook without undo, check or limit and one with an unknown operation
- [x] 3.2 Add matching, targets and tiers; verify tests cover each tier, a safety-critical target, airport equipment, several fitting runbooks and none
- [x] 3.3 Add stored proposals with their rehearsal; verify tests cover a changed cause, a failed rehearsal and a cause that needs confirmation
- [x] 3.4 Add work orders; verify tests cover each reason, a missing closing note, an overdue one and the same reason twice

## 4. Execution

- [x] 4.1 Add the mode, approval and rejection; verify one test for each of the ten checks, each with its recorded refusal
- [x] 4.2 Add execution and check; verify tests cover a T1 restart, a verified rollback that closes the incident, a second request and a program that stops after `started`
- [x] 4.3 Add undo and blocks; verify tests cover an action without effect, an undo that is not completed, a refused action on a blocked resource and its release
- [x] 4.4 Refuse changes and deletions of action records; verify a test tries both on each table, and another rebuilds the history of one action
- [x] 4.5 Add the commands for mode, runs, actions and work orders; verify tests cover each in both languages and its refusal

## 5. Reviews

- [x] 5.1 Add timeline, response times, impact and marked conclusions; verify them against the known times of the configuration fault, and that every line names an existing record
- [x] 5.2 Add preventive records with their rules; verify tests cover both scenarios, accept, decline, the same proposal again and an unconfirmed cause
- [x] 5.3 Show accepted failure modes and the recovery action in later incidents; verify a repeated fault shows both and its ranking is unchanged
- [x] 5.4 Add follow-up work; verify tests cover a missing owner, a due date that has passed and a finished one
- [x] 5.5 Add the commands and the export; verify saved reviews in both languages and that an existing file is not overwritten

## 6. Whole chain

- [x] 6.1 Run the configuration fault with approval from start to accepted review; verify with 20 seeds that the recovery is verified before the fault would end by itself
- [x] 6.2 Run it in advice-only mode, with rejection, and with approval after 3 more minutes; verify each ends as described in design.md
- [x] 6.3 Run the load peak; verify no rollback is proposed and a work order advises more capacity
- [x] 6.4 Run the full load sped up with the new areas; verify each step stays below 5 seconds, and record the result in design.md
- [x] 6.5 Update the README with approval, work orders and reviews; verify each command in it runs as written
