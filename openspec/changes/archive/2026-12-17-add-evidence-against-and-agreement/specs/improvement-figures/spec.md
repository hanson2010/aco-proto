# Spec Delta

## ADDED Requirements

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
