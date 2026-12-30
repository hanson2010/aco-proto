# failure-modes Specification

## Purpose

Holds the knowledge of how equipment fails, applies it to incidents and improves it with what
technicians find, so that experience is not lost.

## Requirements

### Requirement: Failure mode description
The system SHALL describe each failure mode, shown to people as failure signs, by resource type, function, failure, symptoms,
mechanism, required evidence, differences from similar failures, recommended action and source.

#### Scenario: Incomplete description
- **WHEN** a failure mode without symptoms or without a source is loaded
- **THEN** it is refused and the message names the missing part

### Requirement: Matching with evidence
The system SHALL list the failure modes that fit an incident in order, each with the evidence
for it, the evidence against it and the evidence that is missing.

#### Scenario: Similar failure ruled out
- **WHEN** the symptoms fit a worn bearing and a loose belt, and the belt tension is normal
- **THEN** the worn bearing is first and the normal tension is shown as evidence against the loose belt

#### Scenario: Evidence missing
- **WHEN** evidence that a failure mode requires is not available
- **THEN** the match is marked as unconfirmed and a work order asks for the missing check

#### Scenario: Nothing fits
- **WHEN** no failure mode fits the symptoms
- **THEN** the incident states that the failure is unknown, and no failure mode is suggested

#### Scenario: Signs appear later
- **WHEN** a further sign appears while the incident is open
- **THEN** the failure modes are compared again and the incident shows the new result

### Requirement: Findings from the site
The system SHALL ask for the actual finding when a work order based on a failure mode is closed,
and record whether the match was correct, by whom and when.

#### Scenario: Finding left out
- **WHEN** such a work order is closed without a finding
- **THEN** closing is refused and the message names the possible findings

#### Scenario: Match confirmed
- **WHEN** a technician reports a worn bearing as suggested
- **THEN** the confidence of this failure mode rises for the same symptoms

#### Scenario: Match wrong
- **WHEN** the technician reports a jammed object instead
- **THEN** the confidence falls for these symptoms, and the finding is kept with the incident

### Requirement: Versions of knowledge
The system SHALL keep earlier versions of a failure mode and show which version an incident used.

#### Scenario: Description changed later
- **WHEN** a failure mode is changed after an incident was closed
- **THEN** the incident still shows the version that was used
