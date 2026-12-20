## ADDED Requirements

### Requirement: Comparison runs apart from what ACO may do
The simulation page SHALL group fixed limits and no actions as a comparison run at its start, name comparison runs in the
list of runs, and say where they are compared. The card of what ACO may do SHALL say that the choice applies to every
run, and, when the run shown is a comparison run, that ACO proposes nothing there whatever is chosen.

#### Scenario: Comparison run shown
- **WHEN** the run shown was started without actions
- **THEN** the card of what ACO may do says that this run is a comparison run in which ACO proposes nothing

#### Scenario: Usual run shown
- **WHEN** the run shown was started with actions
- **THEN** the card says only what the chosen mode does and that it applies to every run

### Requirement: Only comparable runs offered
"Compare two runs" SHALL offer only pairs of finished runs of the same scenario, seed and content whose settings differ,
each with the settings that differ. A finished run that has such a partner SHALL offer to compare with the newest one.

#### Scenario: Comparison run finished
- **WHEN** a comparison run of the same scenario and seed as a finished usual run has finished
- **THEN** both runs offer "Compare with run N", and the pair is offered under "Compare two runs"

#### Scenario: No pair
- **WHEN** no two finished runs can be compared
- **THEN** the card says so and points to starting a comparison run
