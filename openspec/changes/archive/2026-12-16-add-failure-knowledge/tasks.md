# Tasks

## 1. Descriptions

- [x] 1.1 Read and check failure files; verify a file without signs or source is refused with its name and the missing part
- [x] 1.2 Add `load-failures` with versions; verify a refusal changes nothing, an unchanged file gets no new version, and a viewer may not load
- [x] 1.3 Add `failures` and `failures NAME`; verify both languages
- [x] 1.4 Write the three descriptions for conveyors, marked as assumptions; verify they load without a refusal

## 2. Belt tension

- [x] 2.1 Add the metric, its usual values and 12 measuring points to the generator; verify the other readings of all scenarios are unchanged
- [x] 2.2 Judge a falling metric; verify decline, condition and time left for falling belt tension

## 3. Matching

- [x] 3.1 Find the state of each sign; verify slow, jump, normal and missing, and that advanced wear is no jump
- [x] 3.2 Calculate the fit; verify the cases of the trial in design.md
- [x] 3.3 Compare at each ranking and each hour; verify only changed results are stored and closed incidents keep theirs
- [x] 3.4 Show failures that fit, failures ruled out and missing evidence in `incident`; verify the normal tension speaks against the loose belt, and "unknown" when nothing fits
- [x] 3.5 Store the version with each match; verify an incident still shows it after the file was changed

## 4. Work orders and findings

- [x] 4.1 Show failure, steps and missing checks in the work order; verify the check for belt tension when it is not measured
- [x] 4.2 Add `finish --found`; verify closing without it is refused and names the choices
- [x] 4.3 Learn from findings; verify trust rises after a right and falls after a wrong one, only for the same signs, and the order can change
- [x] 4.4 Show the finding in the review; verify no failure mode is proposed for a described failure

## 5. Whole chain

- [x] 5.1 Run `conveyor-wear` with 20 seeds; verify the worn bearing is first in each
- [x] 5.2 Run a loose belt and a jammed object in tests; verify each is first
- [x] 5.3 Run all other scenarios again; verify their results are unchanged and no failure is named for the IT scenarios
- [x] 5.4 Upgrade a database of the previous version; verify all records are kept
- [x] 5.5 Update the README and `docs/architecture.md`; verify each command in the README runs as written
