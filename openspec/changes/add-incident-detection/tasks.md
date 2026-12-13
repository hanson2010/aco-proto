# Tasks

## 1. Base

- [x] 1.1 Add the order of the areas to the import test; verify it fails when `incidents` uses `simulation`
- [x] 1.2 Add the airport's UTC offset to the settings and show all times with it; verify 02:00 UTC is shown as 10:00 with the offset in both languages, also by the commands of the resource graph
- [x] 1.3 Add metric files for the resource types of the first two scenarios; verify tests refuse a faulty file and a limit that names an unknown field

## 2. Signals

- [x] 2.1 Add the tables and the intake with quarantine; verify tests cover every intake scenario in the spec except retention and full load
- [x] 2.2 Add queries that return a state, source and window; verify tests tell a failed, an empty and a successful query apart for readings, logs, traces and changes
- [x] 2.3 Add retention with kept records; verify tests cover each kind of data, its configured period and a kept record
- [x] 2.4 Add `receive`, `evidence`, `quarantine` and `expire`; verify tests cover each command in both languages and its refusal

## 3. Simulation

- [x] 3.1 Add the clock, runs and random generators; verify two runs with one seed on empty stores give identical data, and two runs in one store stay apart
- [x] 3.2 Add fault and scenario files with their checks; verify tests cover strength, start, duration, spread turned off and an unknown target
- [x] 3.3 Add the configuration fault; verify it contains one change on the database, logs about refused connections and traces that wait for the database
- [x] 3.4 Add the load peak; verify the gateway becomes slow and no change is recorded
- [x] 3.5 Add `scenarios`, `run` and `runs`; verify tests cover each command in both languages and an unknown scenario

## 4. Alerts

- [x] 4.1 Add normal ranges; verify tests cover a daily rise, an earlier fault in the history, an almost constant metric and too little history
- [x] 4.2 Add alerts that start and end; verify tests cover a spike, a lasting change, bad quality and an alert received from outside
- [x] 4.3 Add missing data and the state of a resource; verify tests cover a silent metric, a silent resource and a state that is never shown as normal
- [x] 4.4 Run the configuration fault; verify it raises exactly the 12 alerts listed in design.md

## 5. Incidents

- [x] 5.1 Add grouping; verify tests cover a failure path, a direct common cause, a distant common cause, a common location, a time gap, a repeated alert and a merge
- [x] 5.2 Add the ranking of causes with stored evidence; verify tests cover each part of the score, a failed query, the same reading found twice, and a candidate with normal readings
- [x] 5.3 Add confidence, the unknown cause and the next check; verify tests cover both limits, two similar candidates and one abnormal metric without logs and traces
- [x] 5.4 Add the trigger and the kind of cause; verify tests cover a change on the cause, an unrelated change, no change, an unreadable source of changes, high demand and a silent resource
- [x] 5.5 Add windows and repeated analysis; verify a test adds newer and late data and gets the same causes and confidence
- [x] 5.6 Add similar incidents and closing; verify tests cover a returning fault, a new kind of fault and an incident with active alerts that cannot be closed
- [x] 5.7 Add `incidents`, `incident`, `confirm-cause` and `close`; verify saved results of the configuration fault in both languages

## 6. Whole chain

- [x] 6.1 Add scoring; verify tests cover a match, a wrong cause, a statement that is not allowed, and a changed answer that leaves the incident the same
- [x] 6.2 Run both scenarios with the same settings; verify each gives one incident with the expected cause first, open with ranked causes by minute 2
- [x] 6.3 Remove a relation from the graph of the analysis only; verify the confidence falls or the cause is unknown
- [x] 6.4 Run both scenarios with 10 other seeds; verify the expected cause is first each time, and report any other result
- [x] 6.5 Supply the full load for one hour in real time; verify that no reading is lost and each step ends before the next one is due, and record the result in design.md
- [x] 6.6 Update the README with scenarios and incidents; verify each command in it runs as written
