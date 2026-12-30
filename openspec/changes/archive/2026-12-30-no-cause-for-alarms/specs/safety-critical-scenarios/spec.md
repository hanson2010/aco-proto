## MODIFIED Requirements

### Requirement: Overheated UPS battery
The system SHALL provide a scenario in which the battery of a UPS slowly overheats and a fire alarm
follows in the same room.

#### Scenario: Found before the alarm
- **WHEN** the battery temperature passes its limit
- **THEN** an incident and a work order ask people to check the UPS, before any fire alarm

#### Scenario: Battery beyond its safety limit
- **WHEN** the battery temperature passes its safety limit
- **THEN** the incident becomes P0, all supervisors are notified and a work order asks them to decide about taking the battery out of service

#### Scenario: Possible cause of the alarm
- **WHEN** the fire alarm follows in the same room
- **THEN** its incident shows the hot battery as a possible cause that is not proven

#### Scenario: No cause to confirm
- **WHEN** a fire alarm panel opened an incident
- **THEN** no page, list or command asks a person to confirm its cause, and the incident names the panel that reported the alarm
