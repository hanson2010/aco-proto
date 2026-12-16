# equipment-scenarios Specification

## Purpose

Provides repeatable equipment faults, each with a known correct answer, to show that ACO finds
wear early, names the right failure and acts safely.

## Requirements

### Requirement: Simulated baggage hall
The system SHALL simulate 12 baggage conveyors with speed, motor current, vibration, temperature,
belt tension, light-barrier misses, waiting bags, sorting success and fault codes.

#### Scenario: Normal week
- **WHEN** 7 simulated days run without a fault, including daily peaks
- **THEN** no incident is created

### Requirement: Conveyor bearing wear
The system SHALL provide a scenario in which a conveyor's drive bearing wears: vibration rises for
7 days, motor current rises by 8% and light-barrier misses increase slightly.

#### Scenario: Found early
- **WHEN** the scenario is run
- **THEN** an incident names the conveyor and the worn drive bearing before any limit is reached

#### Scenario: Evidence
- **WHEN** the incident is opened
- **THEN** it shows the vibration pattern, the current trend, earlier work orders for the same model, and the normal belt tension

#### Scenario: Proposed action
- **WHEN** an action is proposed
- **THEN** it is a switch to the standby conveyor with a repair work order, and shows the affected sorting exits and the expected number of delayed bags

#### Scenario: Recovery
- **WHEN** the approved switch has run
- **THEN** it is verified only after sorting success is at least 99.5% and the number of waiting bags has fallen

### Requirement: No automatic stop of a conveyor
The system SHALL NOT propose to stop a working conveyor before its replacement is running.

#### Scenario: Standby not available
- **WHEN** the standby conveyor is itself out of service
- **THEN** no switch is proposed, and a work order suggests a repair time with low flight load

### Requirement: Similar conveyor faults
The system SHALL provide a loose-belt scenario and a jammed-object scenario whose first symptoms
resemble bearing wear.

#### Scenario: Loose belt
- **WHEN** the loose-belt scenario is run
- **THEN** the loose belt is ranked first, supported by the low belt tension

#### Scenario: Jammed object
- **WHEN** the jammed-object scenario is run
- **THEN** the jam is ranked first, supported by a short, sharp rise in motor current

### Requirement: Escalator chain wear
The system SHALL provide a scenario in which an escalator's drive chain wears: step speed drifts,
the handrail falls out of step and vibration rises.

#### Scenario: Advice only
- **WHEN** the scenario is run
- **THEN** an incident names the worn drive chain, and a work order advises people to close the escalator at a quiet time and guide passengers to another way

#### Scenario: Attempt to stop by ACO
- **WHEN** a user asks ACO to stop the escalator
- **THEN** it is refused, because only people on site may do this

#### Scenario: Sudden worsening
- **WHEN** the speed difference between steps and handrail exceeds its safety limit
- **THEN** the incident becomes P0 and the work order advises closing the escalator at once, whatever the flight load
