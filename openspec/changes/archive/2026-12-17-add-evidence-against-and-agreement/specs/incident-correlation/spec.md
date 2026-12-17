# Spec Delta

## ADDED Requirements

### Requirement: Evidence against a candidate
The system SHALL list for each candidate cause the stored records that argue against it: that it
became abnormal after a resource it would affect, and the alerting resources it cannot affect. The
evidence against SHALL NOT change the ranking or the confidence.

#### Scenario: Became abnormal later
- **WHEN** the database is a candidate and became abnormal after the core service that depends on it
- **THEN** the database's evidence against names the core service, both times and the core service's alerts

#### Scenario: Nothing against
- **WHEN** no record argues against the first-ranked candidate
- **THEN** the incident states that no evidence against was found

### Requirement: Ruled-out resources
The system SHALL list the resources that the analysis considered as a common cause and ruled out
because their readings in the window were present, of good quality and normal, each with the
readings. A resource whose readings are missing or bad SHALL NOT be ruled out.

#### Scenario: Common cause with normal readings
- **WHEN** a power circuit feeds two alerting conveyors and its readings stayed normal
- **THEN** the circuit is listed as ruled out with its readings

#### Scenario: Readings missing
- **WHEN** that circuit sent no readings in the window
- **THEN** it is not listed as ruled out

### Requirement: Agreement with the ranking
The system SHALL record with each confirmed cause whether the person chose the first-ranked candidate,
another candidate or a resource outside the list, as ranked by the newest analysis at that moment.

#### Scenario: Person chooses the second candidate
- **WHEN** a user confirms the second-ranked candidate
- **THEN** the confirmation is recorded as another candidate, with the user and the time

#### Scenario: Later analysis
- **WHEN** the incident is analysed again after the confirmation and the ranking changes
- **THEN** the recorded agreement stays as it was

## MODIFIED Requirements

### Requirement: Similar past incidents
The system SHALL show earlier incidents with a similar cause and symptoms, and state what they
have in common and whether their cause was confirmed against the ranking, confirmed in agreement with
it, or not confirmed.

#### Scenario: Known fault returns
- **WHEN** the configuration fault occurs after an earlier one was closed
- **THEN** the new incident refers to the earlier one and its recovery action

#### Scenario: New kind of fault
- **WHEN** no earlier incident is similar
- **THEN** the incident states that none was found

#### Scenario: Earlier cause only agreed
- **WHEN** the earlier incident's cause was confirmed by choosing the first-ranked candidate
- **THEN** the new incident shows that the earlier cause agreed with the ranking
