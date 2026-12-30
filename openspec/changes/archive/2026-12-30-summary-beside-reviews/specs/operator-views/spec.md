## MODIFIED Requirements

### Requirement: Summary of what ACO brought
The Reviews page SHALL always show, beside the reviews and above the statistics, what the finished runs show about ACO: how long the same faults lasted when ACO
acted and when no action was carried out, the measured energy of cooling and the comfort on the same day with and without a
change by ACO, how long before a safety limit was exceeded ACO had warned, and beside each other the runs in which ACO acted
and those in which it only advised. Without a fault or day that occurred both ways it SHALL say which scenario to run again, and in which mode. The pages SHALL
NOT start comparison runs or compare two runs; the command line does.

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
- **WHEN** no run in the other mode exists
- **THEN** the summary names the scenario and seed to run again with "Only advise"

#### Scenario: Different scenarios
- **WHEN** the runs of the two modes cover different scenarios
- **THEN** the summary says that only the sentence about the same faults compares like with like
