## MODIFIED Requirements

### Requirement: Improvement list
The system SHALL list the follow-up work of each review with an owner, a due date and a state. Who accepts a lesson SHALL
own its follow-up work unless another owner is named, and can hand it to someone else on the page of the review. The page of
an incomplete review, the list of reviews and the steps of the incident SHALL say what is missing: lessons to decide,
proposed work to decide, or follow-up work without an owner.

#### Scenario: Follow-up without an owner
- **WHEN** a review has follow-up work that nobody owns
- **THEN** the review is shown as incomplete, with the number of follow-ups without an owner

#### Scenario: Lesson accepted
- **WHEN** Zhao accepts a lesson without naming an owner
- **THEN** Zhao owns its follow-up work, and the review does not wait for an owner
