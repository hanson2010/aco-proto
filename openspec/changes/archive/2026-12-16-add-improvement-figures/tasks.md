# Tasks

## 1. Runs

- [x] 1.1 Store the settings and the start time of each run; verify them, and that a database of the previous version keeps its records
- [x] 1.2 Run with fixed limits only; verify that no usual range is used and that the next run uses them again
- [x] 1.3 Run without actions; verify that nothing is proposed, also in `mode act`

## 2. Figures

- [x] 2.1 Calculate the figures for a range of runs; verify them against values calculated by hand
- [x] 2.2 Show the incidents behind each figure; verify the time to recover
- [x] 2.3 Show "not available" without incidents; verify that no figure is zero instead
- [x] 2.4 Keep wear and comparison runs apart; verify both
- [x] 2.5 Show two periods side by side; verify with different ranges

## 3. Goals

- [x] 3.1 Show each goal as met, missed or not available; verify a mean detection time of 3 minutes as missed
- [x] 3.2 Compare the time to recover with the run without actions; verify a missing run and the time for approvals

## 4. Comparison and repeats

- [x] 4.1 Compare two runs; verify `configuration-fault` with both kinds of limits
- [x] 4.2 Refuse runs that cannot be compared; verify different scenarios, seeds, equal settings and older runs
- [x] 4.3 Count repeated faults; verify that likely causes alone do not count
- [x] 4.4 Mark a preventive record when the fault comes back; verify that an admin can keep or withdraw it

## 5. Completion

- [x] 5.1 State on every output that the data is simulated; verify text, JSON and the exported file in both languages
- [x] 5.2 Update README and `docs/architecture.md`; verify each command runs as written
- [x] 5.3 Run the checks named in design.md; verify their results and state them there
