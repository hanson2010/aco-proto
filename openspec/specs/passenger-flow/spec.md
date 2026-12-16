# passenger-flow Specification

## Purpose

Shows how many people are in each terminal area now and soon, so that people can act before
crowding occurs and cooling can follow demand.

## Requirements

### Requirement: Counts for each area
The system SHALL show for each monitored area the number of people, the queue length, the waiting
time and the time since the last count.

#### Scenario: Counter fails
- **WHEN** the counter of an area sends no data
- **THEN** its number of people is shown as unknown, not as zero

### Requirement: No personal data
The system SHALL accept only counts and times for an area, and refuse data that describes a person.

#### Scenario: Data about a person
- **WHEN** a record contains a name, document number or image
- **THEN** it is refused, its content is not stored, and the refusal is recorded

### Requirement: Forecast for 30 minutes
The system SHALL forecast the number of people in each area for the next 30 minutes as a range,
and show later how accurate earlier forecasts were.

#### Scenario: Flight wave
- **WHEN** four flights board in the east pier within the next 30 minutes
- **THEN** the forecast for the east pier rises before the counts do

#### Scenario: Flight delayed
- **WHEN** one of these flights is delayed by an hour
- **THEN** the next forecast no longer includes its boarding

### Requirement: Advice before crowding
The system SHALL give advice in the business view when the forecast exceeds the configured limit of an area.

#### Scenario: East pier
- **WHEN** the forecast for the east pier exceeds its limit
- **THEN** the business view shows the area, the expected time, the flights involved and possible measures of operations and
  maintenance, such as postponing work there or having a technician stand by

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
