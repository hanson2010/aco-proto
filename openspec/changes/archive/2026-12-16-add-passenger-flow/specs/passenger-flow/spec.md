# Spec Delta

## Purpose

Shows how many people are in each terminal area now and soon, so that people can act before
crowding occurs and cooling can follow demand.

## ADDED Requirements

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
- **THEN** the business view shows the area, the expected time, the flights involved and possible measures such as another gate or more staff
