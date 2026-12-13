# Tasks

## 1. Flight plan

- [x] 1.1 Store flights and their changes; verify a delay of 40 minutes is used and the earlier time stays
- [x] 1.2 Write the plan and delays in the simulation; verify the same seed gives the same plan and other readings are unchanged
- [x] 1.3 Calculate the flight load from the plan; verify it equals the stated load in every scenario
- [x] 1.4 Treat old flight data as unknown; verify with `stalled-feed`

## 2. Use

- [x] 2.1 Add `catalogue/flights.json` with its checks; verify wrong entries are refused
- [x] 2.2 List affected flights; verify a gate, a belt, a whole service and a closed incident
- [x] 2.3 Show them in the airport view; verify both languages and the warning about old data
- [x] 2.4 Find quiet times; verify a belt, no quiet time, and the longest period
- [x] 2.5 Use them in work orders; verify each of the three answers

## 3. Completion

- [x] 3.1 Add the commands `flights` and `quiet`; verify nothing can change the plan
- [x] 3.2 Run the checks named in design.md; verify their results and state them there
- [x] 3.3 Upgrade a database of the previous version; verify its records and earlier runs
- [x] 3.4 Update README and `docs/architecture.md`; verify each command runs as written
