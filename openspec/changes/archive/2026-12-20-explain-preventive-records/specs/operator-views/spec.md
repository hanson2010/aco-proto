## ADDED Requirements

### Requirement: Proposed work on the maintenance page
The maintenance page SHALL list the work that reviews propose (every record that is not a failure mode) while it waits
for a decision, with "Create the work" taking an owner and due date and "Not needed" taking a reason, followed by the
follow-up work already created.

#### Scenario: Create the work
- **WHEN** an operator creates proposed work with an owner
- **THEN** it leaves the proposed list and appears in the follow-up work with that owner

#### Scenario: Not needed
- **WHEN** an operator marks proposed work as not needed with a reason
- **THEN** it leaves the proposed list and the reason is kept
