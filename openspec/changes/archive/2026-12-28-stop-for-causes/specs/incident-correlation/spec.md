## ADDED Requirements

### Requirement: Calculated cause
The system SHALL show, for an open incident whose cause a person has to confirm, the cause that the ranking and similar
earlier incidents together point to, with its score and reasons. Only earlier incidents SHALL count whose cause a person
confirmed or where an action was verified. The calculated cause SHALL NOT change the ranking, its confidence or what ACO may do.

#### Scenario: Earlier incidents point to the second cause
- **WHEN** two causes have similar scores and people confirmed the second one in similar earlier incidents
- **THEN** the second one is shown as the calculated cause, with the numbers of those incidents, and the ranking is unchanged

#### Scenario: No earlier incident
- **WHEN** no similar earlier incident has a known cause
- **THEN** the first-ranked cause is shown, with the statement that only the ranking counts
