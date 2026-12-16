# operations-center Specification

## Purpose

Shows problems of the Airport Operations Center (APOC), and which of several problems comes first.

## Requirements

### Requirement: Old data on the screens
The system SHALL detect that the operations overview takes in no new data, also while its servers look healthy.

#### Scenario: Old data
- **WHEN** the age of the data passes its limit
- **THEN** the overview is the cause, and the system proposes to restart it

### Requirement: Separate problems
The system SHALL keep unrelated problems that begin at nearly the same time in separate incidents with their own priorities.

#### Scenario: Three problems
- **WHEN** light circuits, a staff door and a fence section have a problem within ten minutes
- **THEN** there are three incidents with P2, P1 and P0
