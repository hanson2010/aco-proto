## MODIFIED Requirements

### Requirement: Explained scenarios
A scenario file SHALL be able to explain the scenario to people, in every language: what it is about and what to watch, what
happens at which time, and what ACO should find. The explanation SHALL NOT be part of the scenario that is run or compared.
Every scenario of the catalogue SHALL have an explanation. The Simulation page SHALL show the one of the chosen scenario at the
top of its right column, and that of any run whose scenario is clicked. What happens and what ACO should find gives the cause
away, so it SHALL be closed until a person opens it or a run of the scenario has ended.

#### Scenario: Scenario not run yet
- **WHEN** a person chooses a scenario that has no ended run
- **THEN** the page says what it is about and what to watch, and the rest opens on a click

#### Scenario: Run has ended
- **WHEN** a run of the scenario has ended
- **THEN** the page lists what happens, with the simulated times, and what ACO should find

