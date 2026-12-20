## ADDED Requirements

### Requirement: Lines that open a page
A line in a list that opens the page of an incident or a review SHALL end with › and be highlighted on pointing. The line
of an open incident SHALL say what waits inside it: actions to decide, the cause to confirm, open work orders, or that it
is ready to close.

#### Scenario: Action waits
- **WHEN** an open incident has an action that waits for a decision and an unconfirmed cause
- **THEN** its line says that one action waits for a decision and that the cause is to be confirmed

#### Scenario: Ready to close
- **WHEN** an open incident has no waiting action, no open work order and no active alert
- **THEN** its line says that it is ready to close

#### Scenario: One open incident
- **WHEN** exactly one incident is open
- **THEN** the list says that its page shows how the failure spreads, the evidence, the possible causes and what to decide
