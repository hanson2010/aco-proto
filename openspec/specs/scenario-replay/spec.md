# scenario-replay Specification

## Purpose

Provides simulated faults that can be repeated exactly and have a known correct answer, so that
detection and recovery can be demonstrated and measured without real equipment.

## Requirements

### Requirement: Repeatable scenarios
The system SHALL produce identical metrics, alerts and change events each time a scenario is
run with the same seed.

#### Scenario: Same seed
- **WHEN** a scenario is run twice with the same seed, each time on an empty store
- **THEN** both runs contain the same data with the same simulated times

### Requirement: Separate runs
The system SHALL give each run its own identifier and keep its data apart from other runs.

#### Scenario: Second run
- **WHEN** a scenario is run again without clearing the store
- **THEN** the incidents of the second run contain no data from the first

### Requirement: Configuration fault scenario
The system SHALL provide a scenario in which a faulty database configuration change slows the
flight information services and the gateway.

#### Scenario: Fault is replayed
- **WHEN** the configuration fault scenario is run
- **THEN** one change event on the database is followed by 12 alerts on the database, the services and the gateway

### Requirement: Load-peak scenario
The system SHALL provide a scenario in which a flight peak overloads the flight information services
without any change event.

#### Scenario: Peak is replayed
- **WHEN** the load-peak scenario is run
- **THEN** the gateway becomes slow and no change event is recorded

### Requirement: Scoring against the expected answer
The system SHALL report whether the incident count and the first-ranked cause match the scenario's
expected answer, and whether a run states a conclusion that the scenario lists as not allowed.

#### Scenario: Wrong cause
- **WHEN** a run ranks a resource first that is not the expected cause
- **THEN** the score reports a mismatch and shows both resources

#### Scenario: Conclusion that is not allowed
- **WHEN** a scenario lists "the server has failed" as not allowed and a run states this for a server that only lost its connection
- **THEN** the score reports an error, even if the first-ranked cause is correct

#### Scenario: Analysis is independent of the answer
- **WHEN** the expected answer in a scenario file is changed and the scenario is run again
- **THEN** the incident is the same and only the score differs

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

### Requirement: Adjustable faults
The system SHALL let a scenario set the type, target resource, strength, start, duration and
spread of a fault.

#### Scenario: Fault that does not spread
- **WHEN** a database fault is run with spread turned off
- **THEN** only the database shows abnormal metrics

#### Scenario: Unknown target
- **WHEN** a scenario names a target that is not in the catalogue
- **THEN** the run is refused and the message names the target

### Requirement: Complete simulated evidence
The system SHALL produce the metrics, logs, traces and change events that belong to a simulated
IT fault.

#### Scenario: Evidence of the configuration fault
- **WHEN** the configuration fault scenario is run
- **THEN** it contains log entries about exhausted connections and traces that show where requests wait
