# it-scenarios Specification

## Purpose

Provides IT faults of different kinds, each with a known correct answer, to show that detection and
recovery do not depend on one kind of symptom.

## Requirements

### Requirement: Stalled flight data feed
The system SHALL provide a scenario in which the airport's message service stops passing on flight
updates while all servers and services report normal load and no errors.

#### Scenario: Detection by age of data
- **WHEN** the flight displays have received no update for longer than their limit of 30 seconds
- **THEN** an incident names the message service as the first-ranked cause and the flight displays as affected

#### Scenario: Recovery
- **WHEN** the restart of the message service has been approved and run
- **THEN** the action is verified only after the displays show current data and the waiting updates have been processed

#### Scenario: Quiet night
- **WHEN** no flight updates are due and none arrive
- **THEN** no incident is created

### Requirement: Pier network failure
The system SHALL provide a scenario in which a network switch in one pier fails and the displays
and other devices behind it stop sending data.

#### Scenario: One incident
- **WHEN** the switch fails and 20 devices go silent
- **THEN** one incident names the switch as the first-ranked cause and lists the devices as unknown, not as failed

#### Scenario: Availability of the displays
- **WHEN** all displays of the pier are silent
- **THEN** these minutes of their service are shown as unknown, not as available

#### Scenario: Recovery
- **WHEN** the switch to the standby connection has been approved and run
- **THEN** the action is verified only after all 20 devices send data again

#### Scenario: Failed switch
- **WHEN** the recovery through the standby connection has been verified
- **THEN** a work order for the repair of the switch is created and stays open after the incident is closed

#### Scenario: Standby also fails
- **WHEN** the standby connection does not work in the rehearsal
- **THEN** the action cannot run and a work order for on-site repair is created

### Requirement: Confirmation without supporting evidence
The system SHALL ask a person to confirm the cause when neither logs nor traces support it, even if one
candidate is clearly ahead.

#### Scenario: Many devices silent
- **WHEN** a switch and all devices behind it are silent and no log entry explains it
- **THEN** the switch is ranked first, and no action runs before a person has confirmed the cause

### Requirement: Same settings for all scenarios
The system SHALL handle all IT scenarios with the same analysis settings.

#### Scenario: All IT scenarios
- **WHEN** the configuration fault, load peak, stalled feed and pier network failure are run with unchanged settings
- **THEN** each gives one incident with the expected cause ranked first
