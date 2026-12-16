# service-targets Specification

## Purpose

States how available each service must be and how much of the allowed downtime is left, so that
people act on what matters to the airport.

## Requirements

### Requirement: Availability target
The system SHALL measure the availability of each configured IT service against a target of 99.95% in
consecutive periods of 30 days, and let the target and period be configured for each service.

#### Scenario: Allowance for 30 days
- **WHEN** a service has the default target and no downtime
- **THEN** its remaining allowance is shown as 21.6 minutes

### Requirement: Meaning of available
The system SHALL count a service as unavailable in every minute in which it fails or is slower
than its configured limit.

#### Scenario: Slow service
- **WHEN** the flight displays respond more slowly than their limit for 7 minutes
- **THEN** 7 minutes are taken from the allowance, which leaves 14.6 of 21.6 minutes

#### Scenario: No data
- **WHEN** no measurement arrives for a service
- **THEN** those minutes are shown as unknown and are not counted as available

### Requirement: Warning before the target is missed
The system SHALL warn when the allowance is being used so fast that it will run out before the
period ends.

#### Scenario: Fast use
- **WHEN** a service used half of its allowance on the first day
- **THEN** a warning names the service and the date on which the allowance runs out at this rate

#### Scenario: Target missed
- **WHEN** the allowance is used up
- **THEN** the service is shown as having missed its target, with the incidents that used it

### Requirement: Targets for equipment services
The system SHALL let an equipment service have a target with its own measure, such as sorting
success, and show the measured value next to the target.

#### Scenario: Sorting success
- **WHEN** the target is 99.5% and 994 of 1,000 bags were sorted correctly
- **THEN** 99.4% is shown and the target is shown as missed
