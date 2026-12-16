# Tasks

## 1. Base

- [x] 1.1 Create the package, command line and test folder on top of `add-localisation`; verify `python -m aco --help` works in both languages and the test run succeeds
- [x] 1.2 Add the four tables; verify a test creates them in a new file, reopens it and finds the same content
- [x] 1.3 Read resource and relation types from files; verify tests add a new type by file only and refuse a faulty type file

## 2. Loading

- [x] 2.1 Check catalogue files and collect all errors; verify tests cover each refusal in the spec and a file with three errors
- [x] 2.2 Write a load in one transaction with its history; verify tests cover a first load, a repeated load, a change, a removal and an interrupted load
- [x] 2.3 Add sources and conflicts with their decisions; verify tests cover each row of the table in design.md and a decided conflict that is loaded again
- [x] 2.4 Add `load --check`; verify a test finds the listed changes and an unchanged database

## 3. Queries

- [x] 3.1 Add the impact and cause queries with paths; verify tests check every relation type in both directions, a circle, a location and an unknown resource
- [x] 3.2 List airport services separately; verify tests cover an affected service and none
- [x] 3.3 Leave uncertain entries out and state their number; verify tests cover a waiting relation, a waiting resource and both after confirmation
- [x] 3.4 Add finding by type, domain, location, criticality and tag; verify a test combines three filters

## 4. Commands and upkeep

- [x] 4.1 Add the commands for queries and lookups with `--json`; verify saved results for one IT and one power example in both languages
- [x] 4.2 Add `pending`, `confirm`, `conflicts`, `decide`, `history` and `stale`; verify tests cover each command and its refusal

## 5. Sample airport

- [x] 5.1 Generate a sample airport with at least 300 resources that contains what the 11 scenarios need; verify one transformer affects both domains and at least one airport service, and the files match the generator
- [x] 5.2 Measure the sample airport; verify a load and a query each finish within 1 second on the development machine
- [x] 5.3 Write the README for installation, loading, queries and languages; verify each command in it runs as written
