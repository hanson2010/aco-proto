## MODIFIED Requirements

### Requirement: Proposals on the supervisor page
The supervisor page SHALL list in one card the follow-up work from any run that waits for approval, proposed by a review or by
the LLM, with the number that wait and one line for each. Work of the LLM SHALL have its mark and the same decision:
"Create the follow-up work" with an owner, chosen from the engineers (or, without any, from everybody who may do their work), and a due date, or "Not needed" with a
reason. The card SHALL stand below the causes and actions. The engineer page SHALL list the follow-up work already created.
The supervisor page SHALL show open incidents only. The reviews page SHALL list all closed incidents, the latest first, with those of the run shown marked, each leading to its review,
and the drafted runbooks to accept or decline; a reference case SHALL be decided, and the reports of the LLM on an incident SHALL stand, on the page of its review.

#### Scenario: Work proposed by the LLM
- **WHEN** the LLM has proposed follow-up work from several closed incidents
- **THEN** it stands beside the work that reviews propose, and creating it with an owner makes it follow-up work of the engineer page

#### Scenario: Create the work
- **WHEN** a supervisor creates proposed follow-up work with an owner
- **THEN** it leaves the proposed list and appears in the follow-up work of the engineer page with that owner

#### Scenario: Not needed
- **WHEN** a supervisor marks proposed follow-up work as not needed with a reason
- **THEN** it leaves the proposed list and the reason is kept
