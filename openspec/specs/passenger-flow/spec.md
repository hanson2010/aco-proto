# passenger-flow Specification

## Purpose

Estimates how many people are in each terminal area now and soon, so that cooling can follow demand.

## Requirements

### Requirement: Estimate for each area
The system SHALL estimate for each terminal area through which passengers pass how many people are there, from the flights
and their passenger numbers, and SHALL say that nobody is counted.

#### Scenario: Old flight data
- **WHEN** the flight data is older than its configured limit
- **THEN** the number of people is unknown, not zero

### Requirement: Forecast for 30 minutes
The system SHALL forecast the number of people in each area for the next 30 minutes.

#### Scenario: Flight wave
- **WHEN** four flights board in the east pier within the next 30 minutes
- **THEN** the forecast for the east pier rises before the present estimate does

#### Scenario: Flight delayed
- **WHEN** one of these flights is delayed by an hour
- **THEN** the next forecast no longer includes its boarding
