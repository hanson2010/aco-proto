# perimeter-and-access Specification

## Purpose

Finds problems of the airport fence, the staff doors and the access control system, and leaves the fence and the doors to people.

## Requirements

### Requirement: Reported events
The system SHALL state the cause kind `reported` for a resource that reports an event, and SHALL NOT treat it as a fire alarm.

#### Scenario: Intrusion
- **WHEN** a fence section reports an intrusion
- **THEN** the incident has priority P0, and work orders say what to check and decide
- **AND** no area is blocked for actions

#### Scenario: Open door
- **WHEN** a staff door is open for longer than its limit
- **THEN** the door is the cause, and a work order says to close and check it

### Requirement: Fence and doors are only read
The system SHALL only give advice for fence sections, staff doors and their controllers.

#### Scenario: Approval
- **WHEN** a supervisor approves the advice for a fence section
- **THEN** the system refuses, because only people can do it

### Requirement: Sections that are not watched
The system SHALL show fence sections without data as unknown.

#### Scenario: A fence controller is silent
- **WHEN** a fence controller sends no data
- **THEN** it is the cause, and its sections are unknown

### Requirement: Access control settings
The system SHALL trace slow staff doors to a changed setting of the access control system.

#### Scenario: Wrong setting
- **WHEN** a setting makes the card checks of all door controllers slow
- **THEN** the access control system is the cause, and the system proposes to undo the setting
