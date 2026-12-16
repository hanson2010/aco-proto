# event-intake Specification

## Purpose

Accepts metrics, logs, traces, alerts and change events from any source in one form, and keeps
data that cannot be trusted out of the analysis.

## Requirements

### Requirement: Known resource
The system SHALL accept data into analysis only when it names a resource in the catalogue.

#### Scenario: Unknown resource
- **WHEN** a metric arrives for a resource that is not in the catalogue
- **THEN** it is placed in quarantine with the reason and is not used in analysis

#### Scenario: Missing resource
- **WHEN** an alert arrives without a resource identifier
- **THEN** it is placed in quarantine with the reason and is not used in analysis

### Requirement: Units and quality
The system SHALL store a unit and a quality of good, uncertain or bad with every metric value.

#### Scenario: Wrong unit
- **WHEN** a metric arrives in a unit that differs from the one defined for it
- **THEN** it is placed in quarantine with the reason

#### Scenario: Bad quality
- **WHEN** a metric value is marked as bad
- **THEN** it is stored but does not raise an alert

### Requirement: One time base
The system SHALL store all times in UTC and refuse times that have no time zone.

#### Scenario: Local time with zone
- **WHEN** an event arrives with the time 10:00 at UTC+8
- **THEN** it is stored as 02:00 UTC

#### Scenario: Time without zone
- **WHEN** an event arrives with a time that has no time zone
- **THEN** it is placed in quarantine with the reason

### Requirement: Repeated delivery
The system SHALL store an event only once when the same event identifier arrives again in the
same run.

#### Scenario: Duplicate event
- **WHEN** the same change event is delivered twice
- **THEN** one change event is stored

### Requirement: Visible quarantine
The system SHALL let the user list quarantined data with its reason and source.

#### Scenario: Review rejected data
- **WHEN** the user lists the quarantine after two items were rejected
- **THEN** both items are shown with their reasons and sources

### Requirement: Kinds of data
The system SHALL accept metrics, logs, traces, alerts and change events, and tie each of them to a
resource and a time.

#### Scenario: All evidence for one resource
- **WHEN** a service has sent metrics, logs and traces, and a change was recorded on it
- **THEN** the user can list all four for that service and the same time window

### Requirement: Local time display
The system SHALL show times in the airport's configured time zone.

#### Scenario: Airport at UTC+8
- **WHEN** an event stored as 02:00 UTC is shown for an airport at UTC+8
- **THEN** it is shown as 10:00 together with the time zone

### Requirement: Retention
The system SHALL keep metrics for 30 days, logs for 14, traces for 7 and events for 90 by default,
let each period be configured, and keep incidents, actions, work orders and reviews without limit.

#### Scenario: Expired metric
- **WHEN** a metric value is older than its retention period and no incident uses it as evidence
- **THEN** it is removed

#### Scenario: Evidence of an incident
- **WHEN** a log entry is older than its retention period but is evidence for an incident
- **THEN** it is kept

### Requirement: Prototype scale
The system SHALL handle 300 resources, 1,500 measuring points and 100,000 events a day, with
readings every 15 seconds for IT, 5 seconds for equipment and 60 seconds for energy.

#### Scenario: Full load
- **WHEN** the simulator supplies this load for one hour in real time
- **THEN** no data is lost and every reading is available for analysis before the next one is due

### Requirement: Wrong clocks
The system SHALL place data in quarantine when its time is later than the present by more than a
configured limit, and name the source.

#### Scenario: Clock ahead
- **WHEN** a source sends a reading dated 10 minutes in the future and the limit is 1 minute
- **THEN** the reading is quarantined and the clock of the source is reported as wrong
