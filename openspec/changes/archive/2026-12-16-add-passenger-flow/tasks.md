# Tasks

## 1. Counts

- [x] 1.1 Add the type `people-counter` with its metrics and one counter for each area; verify a silent one gives "unknown", not zero
- [x] 1.2 Refuse records with other fields; verify that neither the record nor its content is stored and the refusal is recorded
- [x] 1.3 Simulate people from the flights; verify the same seed gives the same counts and other readings are unchanged

## 2. Forecast

- [x] 2.1 Forecast from the flight plan with a range; verify it rises before the counts do
- [x] 2.2 Use delays; verify a flight delayed by one hour leaves the forecast of its old time
- [x] 2.3 Handle old flight data and surprising counts; verify no forecast and the mark "unsure"
- [x] 2.4 Keep forecasts and show their accuracy; verify against a calculation by hand

## 3. Advice

- [x] 3.1 Add advice before crowding with its measures and flights; verify one message for each crowding
- [x] 3.2 Add `crowded-pier` in two versions; verify the advice comes before the limit is reached
- [x] 3.3 Run a usual day; verify there is no advice

## 4. Completion

- [x] 4.1 Add the command `areas`; verify both languages
- [x] 4.2 Run the checks named in design.md; verify their results and state them there
- [x] 4.3 Upgrade a database of the previous version; verify its records are kept
- [x] 4.4 Update README and `docs/architecture.md`; verify each command runs as written
