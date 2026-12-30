## MODIFIED Requirements

### Requirement: Work orders
The system SHALL give every work order its incident, reason, recommended steps, assigned team,
due time and state, and require a closing note to close it. An incident SHALL have one open work order for each resource: what
is new changes that order, tells the engineers, and is kept in it with its time. An order that only asks for the cause SHALL
become the one for the confirmed cause. What people have to do at a safety limit SHALL stay on top with its due time. An order
stays open until a person closes it; after that, new work gets a new one. A check of a cause on site SHALL be added
to the open order for its resource, on top and with its own due time. When the check confirms the cause, the engineer closes the order or keeps it open for
its other work; otherwise the order SHALL be closed, unless it is urgent.

#### Scenario: Check added to the advice
- **WHEN** an open work order has the advice for a camera, and an engineer is sent to check whether the camera is the cause
- **THEN** the incident still has one work order, which asks for the check first
- **AND** after the cause is confirmed, the engineer can keep it open with the steps and the due time of the advice

#### Scenario: Cause confirmed, then a safety limit passed
- **WHEN** the cause of a hot UPS battery is confirmed, and the battery later passes its safety limit
- **THEN** the work order that asked for the cause has the steps of the advice, and later becomes urgent with a new due time
- **AND** the incident still has one work order, which lists the three reasons with their times

#### Scenario: Unknown cause
- **WHEN** the cause of an incident is unknown
- **THEN** a work order names the next check that the incident proposes

#### Scenario: Close without a note
- **WHEN** an engineer closes a work order without a closing note
- **THEN** it stays open and the user is asked for the note

#### Scenario: Due time passes
- **WHEN** an open work order passes its due time
- **THEN** it is shown as overdue
