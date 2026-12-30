# improvement-figures Specification

## Purpose

Shows with comparable figures whether operations improve, and makes clear that figures from
simulated faults do not prove results at a real airport.

## Requirements

### Requirement: Operating figures
The system SHALL show for a chosen period the mean times to detect and recover, alerts per
incident, the share of incidents with the correct cause among the first three, action success
and undo rates, and the number of repeated faults.

#### Scenario: Figures can be traced
- **WHEN** the user opens the mean time to recover
- **THEN** the incidents it was calculated from are listed

#### Scenario: Too few incidents
- **WHEN** a period contains no incident
- **THEN** the figures are shown as not available instead of zero

### Requirement: Least time for confirming a cause
The system SHALL count at least the least time of an approval for a cause that was confirmed after the run stopped for it.

#### Scenario: Confirmed while the clock stood still
- **WHEN** a person confirms the cause at the simulated time at which the run stopped
- **THEN** the time to recover is 3 minutes longer than in simulated time

### Requirement: Prototype goals
The system SHALL show the figures against these goals: detection within 2 minutes, the correct
cause among the first three in at least 80% of incidents, and less time to recover than without ACO.
The Reviews page SHALL show the goals at once, and the figures when a person opens them.

#### Scenario: Goal missed
- **WHEN** detection takes 3 minutes on average
- **THEN** the goal is shown as missed

### Requirement: Comparison of two runs
The system SHALL compare two runs of the same scenario and seed that use different settings.

#### Scenario: Fixed limits against normal ranges
- **WHEN** the configuration fault is run once with fixed limits and once with normal ranges
- **THEN** the detection time, number of alerts and incidents, and first-ranked cause of both runs are shown side by side

#### Scenario: Different faults
- **WHEN** the user selects runs of two different scenarios
- **THEN** the comparison is refused with the reason

### Requirement: Repeated faults
The system SHALL count an incident as a repeat when it has the same confirmed cause and failure
mode as an earlier one, and show whether a preventive record was in effect.

#### Scenario: Repeat despite prevention
- **WHEN** a fault returns after its change rule was accepted
- **THEN** the incident is shown as a repeat and the rule is marked for review

### Requirement: Simulated results marked
The system SHALL mark every figure and comparison as based on simulated data.

#### Scenario: Exported figures
- **WHEN** the figures are exported
- **THEN** the export contains this statement

### Requirement: Agreement figure
The system SHALL show for a chosen period the share of confirmed causes that agreed with the
first-ranked candidate, the incidents it was calculated from, and a warning when the share is above
the configured limit. Below the configured number of confirmations the figure SHALL be shown as not
available.

#### Scenario: Almost always agreed
- **WHEN** 19 of 20 confirmations in a period chose the first-ranked candidate and the limit is 90%
- **THEN** the figure shows 95% with a warning that people may be confirming without checking

#### Scenario: Too few confirmations
- **WHEN** a period has fewer confirmations than configured
- **THEN** the figure is shown as not available instead of a share
