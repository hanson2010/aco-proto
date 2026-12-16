# condition-trends Specification

## Purpose

Finds equipment that is slowly getting worse before it fails, and states how certain the estimate
is, so that maintenance can be planned.

## Requirements

### Requirement: Slow decline
The system SHALL report a declining condition when one or more related metrics of a resource move
steadily away from their normal values, even if none has reached its limit.

#### Scenario: Several small changes
- **WHEN** vibration rises slowly over 7 days and motor current rises by 8%, both below their limits
- **THEN** one declining-condition alert names the conveyor and both metrics

#### Scenario: More load
- **WHEN** motor current rises because the conveyor carries more baggage, and vibration is normal for that load
- **THEN** no declining-condition alert is raised

#### Scenario: Normal again
- **WHEN** vibration rises for one day and returns to normal
- **THEN** no declining-condition alert is raised

### Requirement: Normal values for the present load
The system SHALL judge metrics that show wear against their normal value for the present load, and
keep this normal value fixed, so that slow wear does not become normal.

#### Scenario: Wear goes on
- **WHEN** vibration has been above its normal range for several days and goes on rising
- **THEN** its alert stays active

#### Scenario: Still learning
- **WHEN** there are readings of fewer than 3 days
- **THEN** only fixed limits raise alerts, and the condition is shown as unknown because normal values are still being learned

### Requirement: One incident for one decline
The system SHALL add later alerts of a resource with wear to its open incident, whenever they start.

#### Scenario: Second metric days later
- **WHEN** motor current leaves its normal range 2 days after vibration did, and the incident is still open
- **THEN** the alert joins this incident and no second incident is created

### Requirement: Condition value
The system SHALL show a condition value from 0 (failed) to 1 (as new) for monitored equipment,
with the metrics that lowered it.

#### Scenario: Explained value
- **WHEN** the condition value of a conveyor falls
- **THEN** the user sees which metrics lowered it and by how much

#### Scenario: Missing readings
- **WHEN** a metric needed for the value has no current reading
- **THEN** the value is shown as unknown, not as good

#### Scenario: Standing still
- **WHEN** a standby conveyor has not been running
- **THEN** its value is shown as unknown, with this reason

### Requirement: Estimated time left
The system SHALL estimate when a declining resource reaches its limit as a range from earliest to
latest, and state how much data the estimate is based on.

#### Scenario: Steady decline
- **WHEN** a decline has been steady for 7 days
- **THEN** the earliest and latest expected dates are shown

#### Scenario: Too little data
- **WHEN** there is not enough data for an estimate
- **THEN** none is shown and the reason is stated

### Requirement: New start after maintenance
The system SHALL start new normal values for a resource when a replacement of the worn part is
recorded.

#### Scenario: Bearing replaced
- **WHEN** a work order is closed with a replaced bearing
- **THEN** the condition is judged by the readings after the replacement, and the earlier history is kept
