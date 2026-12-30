# roles-and-access Specification

## Purpose

Gives each person the rights that fit their task, with roles from operations, so that every decision has
a responsible person.

## Requirements

### Requirement: Roles
The system SHALL give every person one of these roles: admin, duty manager, supervisor, engineer or viewer, and list them in this order, the highest first. All may see everything
except restricted documents. An admin may do everything, so that one person can show ACO, but SHALL NOT be part of the escalation.

#### Scenario: Person without a role
- **WHEN** a person without a role tries to open an incident
- **THEN** access is refused and the refusal is recorded

#### Scenario: First person
- **WHEN** no person has been entered yet
- **THEN** only a first admin can be entered, and everything else is refused with this explanation

### Requirement: Rights of a viewer
The system SHALL let a viewer see everything and change their own settings, and nothing else, also when something was escalated.
It SHALL send a viewer no messages, unless they choose some.

#### Scenario: Corporate management
- **WHEN** a viewer opens an incident that was escalated
- **THEN** everything about it is shown without anything to decide, the page says who can close it, and a request to approve its action is refused and recorded

### Requirement: Rights of a duty manager
The system SHALL let a duty manager see everything, change their own settings, and act in place of a supervisor or an engineer on
incidents that were escalated to them, with their actions, work orders and fire alarms, and on nothing else.

#### Scenario: Duty manager tries to act
- **WHEN** a duty manager tries to confirm a cause, close a work order or approve an action that was not escalated
- **THEN** it is refused with this reason and the refusal is recorded

#### Scenario: Escalated incident
- **WHEN** an incident was escalated and the duty manager approves its action
- **THEN** the action may run, and the duty manager's name and the time are recorded

### Requirement: Rights of an engineer
The system SHALL let an engineer do all that a duty manager may and also enter the result of a check on site, close work
orders, record inspections, finish follow-up work, report problems and let a waiting run go on.

#### Scenario: Result of a check
- **WHEN** an engineer closes the work order of a check and states the cause
- **THEN** the cause counts as confirmed by the engineer

#### Scenario: Engineer tries to approve
- **WHEN** an engineer tries to approve a T2 action
- **THEN** it is refused, the refusal is recorded, and the supervisors are shown as approvers

### Requirement: Rights of a supervisor
The system SHALL let a supervisor do all that an engineer may and also run scenarios, take charge of incidents, confirm causes,
send engineers, ask for actions, approve or reject actions, accept preventive records and runbooks, state that a fire alarm is
over, and announce maintenance.

#### Scenario: Approval
- **WHEN** a supervisor approves a T2 action of medium risk
- **THEN** the action may run, and the supervisor's name and the time are recorded

### Requirement: Rights of an admin
The system SHALL let an admin manage people, roles and settings, import and confirm resource data, turn advice-only mode on or off,
and do all that a supervisor may. It SHALL NOT send admins work, and SHALL notify them of incidents only if they chose so.

#### Scenario: Import of resource data
- **WHEN** an admin imports resources and relations
- **THEN** the import is accepted and recorded with the admin's name

#### Scenario: One person shows everything
- **WHEN** the only person is an admin who takes charge of an incident, approves its action and closes it
- **THEN** all of it is accepted and recorded with the admin's name, and no message about it was sent to the admin

#### Scenario: Last admin
- **WHEN** the only admin tries to give up this role
- **THEN** it is refused, because nobody could manage people any more

### Requirement: Roles of earlier versions
The system SHALL keep a viewer of an earlier version as a viewer, and make a user a supervisor and a duty officer a duty manager.

#### Scenario: Older database
- **WHEN** ACO opens a database with viewers and users
- **THEN** they keep their names, settings, passwords and messages, with the new roles

### Requirement: Business view and technical view
The system SHALL offer two views of an incident to every role: the business view with affected
services, flights, passengers and progress, and the technical view with causes, evidence and actions.

#### Scenario: Switch of view
- **WHEN** a duty manager switches the configuration fault incident from the business view to the technical view
- **THEN** the ranked causes and their evidence are shown, and the duty manager's rights stay the same

### Requirement: Reported problems
The system SHALL link a problem that an engineer reports with an airport service to an open incident that
affects this service, or otherwise create a work order.

#### Scenario: Known problem
- **WHEN** an engineer reports slow flight displays while the configuration fault incident is open
- **THEN** the report is added to that incident

#### Scenario: Unknown problem
- **WHEN** no open incident affects that service
- **THEN** a work order is created
