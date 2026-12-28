## ADDED Requirements

### Requirement: Pages for the supervisor and the engineer
The web interface SHALL have a page for the supervisor of a shift, with the causes to confirm or to have checked, the actions
to approve, the open work of the staff and the open incidents, and a page for the engineers on site, with the checks of a
cause first and all other work orders. The rights of a person SHALL be the same on every page.

#### Scenario: Staff sent from the supervisor page
- **WHEN** a user sends staff to check a cause while the run waits and nothing else waits for people
- **THEN** the run goes on, and the engineer page shows the work order

#### Scenario: Run waits for a result
- **WHEN** the time for a check is over
- **THEN** every page says so and leads to the engineer page, where the result can be entered
