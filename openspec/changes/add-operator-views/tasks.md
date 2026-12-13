# Tasks

## 1. Server

- [x] 1.1 Add `serve` and deliver pages and files; verify that it is reachable only from this computer and refuses unknown addresses
- [x] 1.2 Choose a person and check rights on every request; verify each role, also without a chosen person
- [x] 1.3 Refuse changes from other websites; verify a wrong origin and a missing key
- [x] 1.4 Add uPlot and the symbols with their licences; verify that no page loads anything from the internet

## 2. Overview

- [x] 2.1 Show state, waiting decision, incidents by priority and load against limits; verify with `flight-peak-change`
- [x] 2.2 Show all resources with their state; verify that "no data" differs from "normal" without colour
- [x] 2.3 Show the airport view; verify that services, flights and the waiting decision come first
- [x] 2.4 Show details of a resource in the side panel; verify a measured resource and one without data
- [x] 2.5 Load the overview quickly; verify less than 1 second with 349 resources and 1,500 measuring points

## 3. Incident

- [x] 3.1 Show steps and timeline from the first event to the lesson; verify that a missing step is shown as missing
- [x] 3.2 Draw the failure path; verify that `voltage-dip` leads from the power supply to baggage, cooling and the server room
- [x] 3.3 Show evidence with charts; verify usual range, limit and change
- [x] 3.4 Show original records; verify a Chinese log entry for an English reader
- [x] 3.5 Take charge, confirm a cause, approve, reject, close and write notes; verify the rule of two admins and each refusal

## 4. Other pages

- [x] 4.1 Services, equipment and settings; verify their values against the commands
- [x] 4.2 Reviews, preventive records, figures and comparison; verify their values against the commands
- [x] 4.3 Start, follow and continue a run; verify each speed, a second run at the same time and closing ACO during a run
- [x] 4.4 LLM answers and documents; verify with the stand-in that drafts are marked

## 5. Language and export

- [x] 5.1 Change the language on every page; verify that the open incident and a typed closing note are kept
- [x] 5.2 Export reviews, figures and comparisons as one HTML file; verify sources, time, simulated data and unconfirmed content
- [x] 5.3 Limit the export by role; verify with a viewer

## 6. Completion

- [x] 6.1 Check every page with pictures in both languages, light and dark; verify that nothing overlaps or is cut off
- [x] 6.2 Update README, `docs/architecture.md`, the survey and `config.yaml`; verify each command runs as written
- [x] 6.3 Run the checks named in design.md; verify their results and state them there
