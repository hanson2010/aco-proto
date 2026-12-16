# Tasks

## 1. People

- [x] 1.1 Add `people` before `graph` in the order of the areas; verify the import test fails when `people` uses `graph`
- [x] 1.2 Add people, roles and the first admin; verify tests cover an empty database, a second admin, a removed person and the last admin
- [x] 1.3 Add `me`, the optional `--by` and the refusal of people without a role; verify every command except `--help`, `lang` and `me` is refused and recorded
- [x] 1.4 Check the right for every decision in each `service.py`; verify one table-driven test tries each decision as viewer, user and admin
- [x] 1.5 Store language and view with the person; verify two people on one computer get their own language
- [x] 1.6 Bring older databases up to date; verify a database of the present version keeps its incidents, actions and reviews, and gives nobody a role

## 2. Alerts and incidents

- [x] 2.1 Add the growing records of an incident; verify a test refuses changes and the review timeline is unchanged for the configuration fault
- [x] 2.2 Open incidents again or refer to the earlier one; verify tests cover 50 repeats, a return after 10 minutes and after 2 hours, a merged incident and an action that was already tried
- [x] 2.3 Add unstable alerts; verify 10 crossings in 10 minutes give one, and that both scenarios give none with 20 seeds each
- [x] 2.4 Add one alert for a collection point and for silent resources behind another; verify 12 silent conveyors give one alert and are shown as unknown
- [x] 2.5 Add maintenance; verify tests cover a named resource, one that depends on it, an unrelated one, the end with and without an active alert, and an early end

## 3. Availability and priority

- [x] 3.1 Add `targets.json` with checks on load and the measurement of minutes; verify 21.6, 14.6 after 7 slow minutes, unknown minutes and late readings
- [x] 3.2 Add warnings, missed targets and `used_before`; verify the date when half is used on the first day, and the incidents named for a missed target
- [x] 3.3 Add targets with a share; verify 994 of 1,000 is shown as 99.4% and missed
- [x] 3.4 Add priorities with reasons; verify the five examples in design.md and each rule that raises a priority

## 4. Notifications

- [x] 4.1 Add choices; verify tests cover services, systems, defaults of each role, an unknown service and a reset
- [x] 4.2 Add messages for new and more urgent incidents; verify one message per person for the configuration fault with 20 seeds, two languages, and all admins when nobody chose it
- [x] 4.3 Add `take` and escalation; verify tests cover each priority, taking by confirming and by approving, and no second escalation
- [x] 4.4 Add the figures about noise; verify 12 alerts, 1 incident and 1 message per person, with escalations apart
- [x] 4.5 Add both views and reported problems; verify the rights stay the same in both, and tests cover a known and an unknown problem

## 5. Risk

- [x] 5.1 Add the flight load to scenarios and `signals`; verify tests cover a period, an unknown load and the next lower load
- [x] 5.2 Add the risk with the value of each factor; verify one test for each cell of the table, for the step up and for a safety-critical target
- [x] 5.3 Add approval by admins; verify tests cover each cell of risk and tier, the same admin twice, and too few admins
- [x] 5.4 Evaluate the risk again before execution; verify tests cover a rise to medium and to high after approval, and a fall
- [x] 5.5 Show the risk of waiting and a later time; verify a failing service, a working one with and without a known quieter period
- [x] 5.6 Add requests for a runbook; verify tests cover one that fits, one that does not and one that was tried

## 6. Whole chain

- [x] 6.1 Add all commands; verify tests cover each in both languages and its refusal
- [x] 6.2 Run both scenarios with the earlier expectations of 20 seeds; verify cause, action and recovery are unchanged
- [x] 6.3 Run the configuration fault from message to review with a user and an admin; verify who may do what at each point
- [x] 6.4 Run the full load sped up; verify each step stays below 5 seconds, and record the result in design.md
- [x] 6.5 Update the README, starting with the first admin; verify each command in it runs as written
