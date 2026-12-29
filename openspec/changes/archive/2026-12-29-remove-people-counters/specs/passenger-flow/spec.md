## ADDED Requirements

### Requirement: Estimate for each area
The system SHALL show for each terminal area through which passengers pass about how many people are there, estimated from the
flights and their passenger numbers, and SHALL say that nobody is counted.

#### Scenario: Old flight data
- **WHEN** the flight data is older than its configured limit
- **THEN** the number of people is shown as unknown, not as zero

## MODIFIED Requirements

### Requirement: Forecast for 30 minutes
The system SHALL forecast the number of people in each area for the next 30 minutes as a range.

#### Scenario: Flight wave
- **WHEN** four flights board in the east pier within the next 30 minutes
- **THEN** the forecast for the east pier rises before the present estimate does

## REMOVED Requirements

### Requirement: Counts for each area

### Requirement: No personal data
