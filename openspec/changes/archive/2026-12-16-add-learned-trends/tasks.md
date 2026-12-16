# Tasks

## 1. Rule

- [x] 1.1 Add the condition against a single jump; verify that the new scenario reports no decline and that wear is reported on the same day as before

## 2. Detection

- [x] 2.1 Create learning runs from the files of the simulation; verify their normal values and scatter against a full run
- [x] 2.2 Learn a version; verify that the same seed gives the same table
- [x] 2.3 Compare it with the rule on other runs; verify a version that passes, and one refused for each of the three conditions
- [x] 2.4 Put a version into use or stop it; verify that only an admin can, and that person and time are recorded

## 3. Incidents

- [x] 3.1 Show learned warnings; verify one incident if both warn, and no proposal while only the learned method warns
- [x] 3.2 Keep every warning of the rule; verify it while the learned method keeps watching
- [x] 3.3 Give no advice for unknown conditions; verify each reason

## 4. When to step in

- [x] 4.1 Advise to watch, inspect or repair; verify each situation of the table in design.md
- [x] 4.2 Show the cost of acting now and of waiting, and take the time into the work order; verify both by hand

## 5. Completion

- [x] 5.1 Run the checks named in design.md; verify their results and state them there
- [x] 5.2 Upgrade a database of the previous version; verify its records are kept
- [x] 5.3 Update README, `docs/architecture.md` and `docs/requirements/`; verify each command runs as written
