# Spec Delta

## ADDED Requirements

### Requirement: Maintenance that waits for a crowd
The system SHALL name announced maintenance of a resource in an area with crowding advice when it has not begun and would
begin before the crowd has gone, and SHALL tell admins and users once about each. It SHALL let a person with the right to
work postpone such maintenance, and SHALL refuse to postpone any other. Postponed maintenance SHALL hide no alerts while it
waits, and SHALL begin when the advice ends, or as announced if that is later, with the length that was announced.

#### Scenario: Postponed until the crowd has gone
- **WHEN** maintenance on an air handler of the east pier is announced to begin during an expected crowd there, and a person postpones it
- **THEN** it begins when the pier is no longer crowded, lasts as long as announced, and the announced times are kept

#### Scenario: Nothing to postpone
- **WHEN** a person postpones maintenance that begins after the crowd, or in another area
- **THEN** it is refused and nothing changes

## MODIFIED Requirements

### Requirement: Advice before crowding
The system SHALL give advice in the business view when the forecast exceeds the configured limit of an area.

#### Scenario: East pier
- **WHEN** the forecast for the east pier exceeds its limit
- **THEN** the business view shows the area, the expected time, the flights involved and possible measures of operations and
  maintenance, such as postponing work there or having a technician stand by
