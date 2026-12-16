# reset Specification

## Purpose

Takes ACO back to the state before its first run, without entering or loading anything again.

## Requirements

### Requirement: Back to the beginning
The system SHALL let an admin remove all runs and everything that came from them, and SHALL keep people, the airport, measuring
points, failure knowledge, documents and the learned method.

#### Scenario: The same run again
- **WHEN** an admin resets the database and runs a scenario that ran first before
- **THEN** it gets the same run and incident numbers and the same cause as the first time

### Requirement: A copy first
The system SHALL save a copy of the database before it removes anything, and remove nothing if the copy fails.

#### Scenario: No copy possible
- **WHEN** the copy cannot be written
- **THEN** the reset is refused and the database is unchanged

### Requirement: No reset during a run
The system SHALL refuse a reset while a run is active, unless the admin states that its program no longer runs.

#### Scenario: Active run
- **WHEN** a run is active
- **THEN** the reset is refused and names the run
