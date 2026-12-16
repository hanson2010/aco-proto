# flight-peak-scenarios Specification

## Purpose

Tests whether ACO can tell too little capacity from a fault when many systems are under load at the
same time.

## Requirements

### Requirement: Flight peak across systems
The system SHALL provide a scenario in which a flight peak fills the east pier, raises the cooling
demand, brings a power supply near its limit and slows the flight information services.

#### Scenario: Peak recognised
- **WHEN** the scenario is run
- **THEN** the resulting incidents and advice are linked to the flight peak, and each incident states that no change was recorded

#### Scenario: No needless action
- **WHEN** responses are proposed
- **THEN** none of them undoes a change or restarts a healthy resource

#### Scenario: Advice in both views
- **WHEN** the incidents are opened
- **THEN** the business view shows advice on gates and staff, and the technical view shows advice on capacity, each with its reason

### Requirement: Power limit ahead
The system SHALL warn before the expected load of a power supply exceeds its limit, and advise which
loads people could reduce.

#### Scenario: Cooling demand rises
- **WHEN** the expected load exceeds the limit within the next hour
- **THEN** a warning names the supply, the expected time and the loads that are not safety-critical

### Requirement: Fault hidden in a peak
The system SHALL provide the same peak with a faulty configuration change on the flight information
database.

#### Scenario: Both explained
- **WHEN** this scenario is run
- **THEN** the incident on the flight information services names the database and the change, and the crowding and power advice is still linked to the peak

#### Scenario: Unrelated change
- **WHEN** the only change during the peak was made to a system without a path to the affected resources
- **THEN** no incident names that change as its trigger
