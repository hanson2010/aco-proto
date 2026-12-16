# roles-and-access Specification

## Purpose

Gives each person the rights that fit their task, with three simple roles, so that every decision has
a responsible person.

## Requirements

### Requirement: Three roles
The system SHALL give every person one of three roles: admin, user or viewer.

#### Scenario: Person without a role
- **WHEN** a person without a role tries to open an incident
- **THEN** access is refused and the refusal is recorded

#### Scenario: First person
- **WHEN** no person has been entered yet
- **THEN** only a first admin can be entered, and everything else is refused with this explanation

### Requirement: Rights of a viewer
The system SHALL let a viewer see everything except restricted documents and change nothing but
their own settings, such as language and notifications.

#### Scenario: Viewer tries to act
- **WHEN** a viewer tries to confirm a cause, close a work order or approve an action
- **THEN** it is refused and the refusal is recorded

### Requirement: Rights of a user
The system SHALL let a user do all that a viewer may and also import and confirm resource data, run
scenarios, accept incidents, confirm causes, ask for actions, handle work orders, announce maintenance
and report problems.

#### Scenario: Import of resource data
- **WHEN** a user imports resources and relations
- **THEN** the import is accepted and recorded with the user's name

#### Scenario: User tries to approve
- **WHEN** a user tries to approve a T2 action
- **THEN** it is refused, the refusal is recorded, and the admins are shown as approvers

### Requirement: Rights of an admin
The system SHALL let an admin do all that a user may and also approve or reject actions, accept preventive
records and runbooks, turn advice-only mode on or off, and manage people, roles and settings.

#### Scenario: Approval
- **WHEN** an admin approves a T2 action of medium risk
- **THEN** the action may run, and the admin's name and the time are recorded

#### Scenario: Last admin
- **WHEN** the only admin tries to give up this role
- **THEN** it is refused, because nobody could approve actions any more

### Requirement: Business view and technical view
The system SHALL offer two views of an incident to every role: the business view with affected
services, flights, passengers and progress, and the technical view with causes, evidence and actions.

#### Scenario: Switch of view
- **WHEN** a viewer switches the configuration fault incident from the business view to the technical view
- **THEN** the ranked causes and their evidence are shown, and the viewer's rights stay the same

### Requirement: Reported problems
The system SHALL link a problem that a user reports with an airport service to an open incident that
affects this service, or otherwise create a work order.

#### Scenario: Known problem
- **WHEN** a user reports slow flight displays while the configuration fault incident is open
- **THEN** the report is added to that incident

#### Scenario: Unknown problem
- **WHEN** no open incident affects that service
- **THEN** a work order is created
