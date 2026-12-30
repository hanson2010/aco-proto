## MODIFIED Requirements

### Requirement: Improvement list
The system SHALL list the follow-up work of each review with an owner, a due date and a state. The page of a review SHALL
show its follow-up work, where the owner can be changed. A review SHALL have no state: every closed incident can be reviewed at any time.
In the steps of the incident, the reference case SHALL count under the review only, and follow-up work under the follow-up only,
with what waits for approval or has no owner.

#### Scenario: Follow-up without an owner
- **WHEN** an incident has follow-up work that nobody owns
- **THEN** the last step of the incident gives the number of follow-ups without an owner
