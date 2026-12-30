## MODIFIED Requirements

### Requirement: Improvement list
The system SHALL list the follow-up work of each review with an owner, a due date and a state. The page of a review SHALL
show its follow-up work, where the owner can be changed. The page of an incomplete review, the list of reviews and the steps of the incident SHALL say what is missing: a reference case to decide,
proposed work to decide, or follow-up work without an owner.

#### Scenario: Follow-up without an owner
- **WHEN** a review has follow-up work that nobody owns
- **THEN** the review is shown as incomplete, with the number of follow-ups without an owner

## ADDED Requirements

### Requirement: Reference case on the page of a review
The page of a review SHALL ask whether the incident is kept as a reference case, and say that later incidents with the same
cause and similar alerts then point to it and that it changes no scores and no runbooks. A reference case SHALL have no
follow-up work unless an owner or a due date is named. The list of reviews and the similar incidents of a later incident SHALL
mark reference cases.

#### Scenario: Kept
- **WHEN** a supervisor keeps an incident as a reference case and the same fault is replayed
- **THEN** the new incident marks it among its similar incidents, with unchanged scores
- **AND** the review waits for no owner because of it

#### Scenario: Other kinds
- **WHEN** a review proposes an inspection, rule change, drill or capacity item
- **THEN** the page of the review does not show it and says how many proposed work items wait on the supervisor page

### Requirement: Review document separates the reference case and work
The review document SHALL list the reference case apart from the other records, which stand under proposed work decided on
the supervisor page.

#### Scenario: Export
- **WHEN** a review with a reference case and an inspection item is exported
- **THEN** the inspection is under the proposed work and the reference case under its own heading

## REMOVED Requirements

### Requirement: Lessons explained on the page of a review

### Requirement: Review document separates lessons and work
