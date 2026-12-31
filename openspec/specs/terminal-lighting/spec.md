# terminal-lighting Specification

## Purpose

Tells a local fault of the terminal lighting apart from a fault of the building control system.

## Requirements

### Requirement: Cause of dark areas
The system SHALL state whether a lighting controller or the building control system causes low brightness.

#### Scenario: Failed circuits
- **WHEN** light circuits of one controller fail
- **THEN** that controller is the cause, and a work order says what to check

#### Scenario: Wrong schedule
- **WHEN** a changed schedule darkens all areas
- **THEN** the building control system is the cause, and the system proposes to undo the setting

#### Scenario: Errors after the darkness
- **WHEN** the areas become dark before the building control system reports errors
- **THEN** all areas are in the incident when the system asks a person to confirm the cause
