## ADDED Requirements

### Requirement: Overloaded power circuit
The system SHALL provide a scenario in which the load of the east pier's power circuit rises above its limit while the other
circuits stay below theirs, and SHALL advise people how to reduce the load. ACO SHALL switch nothing.

#### Scenario: One circuit beyond its limit
- **WHEN** the scenario is run
- **THEN** one P1 incident names the circuit as overloaded, and a work order lists the steps

#### Scenario: No forecast without chillers
- **WHEN** a measured circuit supplies no chiller
- **THEN** its present load is shown against its limit, and the output says that ACO cannot calculate a forecast for it
