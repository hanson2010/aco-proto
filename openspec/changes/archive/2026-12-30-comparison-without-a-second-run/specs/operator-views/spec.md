## MODIFIED Requirements

### Requirement: Summary of what ACO brought
The Reviews page SHALL show, beside the reviews, what ACO brought in the run that the pages show, once it has finished: how long
the same fault lasted when ACO acted and when no action was carried out, the measured energy of cooling and the comfort on the
same day with and without a change by ACO, how long before a safety limit was exceeded ACO had warned, and the figures of this run. It SHALL
name the run that it is compared with, of the same scenario and seed in the other mode. Without one, ACO SHALL calculate the same run without
actions in the background, on a copy of the database and without adding a run, say so meanwhile, store the result, and
show the figures of both side by side.
The statistics over all runs SHALL stand below, with the goals at once and, when a person opens it, the same over all finished
runs, with those in which ACO acted beside those in which it only advised. The pages SHALL
NOT compare two chosen runs; the command line does.

#### Scenario: Older run chosen
- **WHEN** a person chooses an older run
- **THEN** the first card is about this run, and the statistics over all runs stay the same

#### Scenario: Same scenario in both modes
- **WHEN** a scenario was run with an action carried out, and again with the same seed while ACO only advised
- **THEN** the summary says how long the fault lasted each time and how much shorter it was

#### Scenario: Day without a fault
- **WHEN** ACO changed the chilled water temperature in a run, and the same scenario and seed was run without a change
- **THEN** the summary says how much energy cooling used each time, and which share of the readings was in the comfort range

#### Scenario: Equipment that only people may act on
- **WHEN** a value such as the temperature of a UPS battery exceeds its safety limit after ACO opened the incident
- **THEN** the summary says how long before the limit ACO warned, and claims no shorter fault

#### Scenario: Only one mode so far
- **WHEN** ACO acted in a run, no run in the other mode exists, and a person opens the Reviews page
- **THEN** ACO calculates the same run without actions, and the summary then shows the comparison

#### Scenario: Different scenarios
- **WHEN** the runs of the two modes cover different scenarios
- **THEN** the summary says that only the sentence about the same faults compares like with like
