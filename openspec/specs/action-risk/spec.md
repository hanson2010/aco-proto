# action-risk Specification

## Purpose

Evaluates how risky an action is under the conditions of the moment, so that approval and timing
follow from the risk and not from a fixed timetable.

## Requirements

### Requirement: Risk evaluation
The system SHALL evaluate the risk of every proposed action from the criticality of its targets,
the airport services it may interrupt, the current flight load, whether it can be undone, the
confidence in the cause and the rehearsal result.

#### Scenario: Explained result
- **WHEN** an action is proposed
- **THEN** its risk is shown as low, medium or high, with the value of each factor

#### Scenario: Unknown factor
- **WHEN** the current flight load is not known
- **THEN** it is treated as a flight peak and the evaluation states this

### Requirement: Risk never lowers a tier
The system SHALL use the evaluated risk only to add restrictions to the action's tier, never to
remove them.

#### Scenario: Low risk on a safety-critical resource
- **WHEN** an action on a safety-critical resource is evaluated as low risk
- **THEN** it stays T3

### Requirement: Decision from risk
The system SHALL run or offer an action by risk: low follows its tier; medium needs the
approval of a supervisor; high needs the approval of two different people, such as two supervisors, or waits.

#### Scenario: Restart outside the peak
- **WHEN** a T1 restart is evaluated as low risk
- **THEN** it runs without approval

#### Scenario: Same restart during the peak
- **WHEN** the same restart is evaluated as medium risk because of a flight peak
- **THEN** it waits for the approval of a supervisor

#### Scenario: High risk
- **WHEN** a rollback would interrupt the flight displays of a whole terminal during a flight peak
- **THEN** it runs only after two different supervisors have approved it

#### Scenario: Same supervisor twice
- **WHEN** one supervisor approves a high-risk action a second time
- **THEN** the second approval is refused and the action keeps waiting

### Requirement: Risk of waiting
The system SHALL show the expected effect of not acting next to the risk of the action, and a
suggested later time when waiting lowers the risk.

#### Scenario: Waiting is worse
- **WHEN** the flight displays are already failing during a peak and the rollback was rehearsed successfully
- **THEN** the proposal shows that waiting prolongs the failure, and supervisors can approve at once

#### Scenario: Waiting is better
- **WHEN** a worn but working resource is to be switched over during a peak
- **THEN** the proposal suggests the next period of low flight load

### Requirement: Evaluation before execution
The system SHALL evaluate the risk again immediately before an approved action runs, and require a
new approval when the risk has risen.

#### Scenario: Peak begins after approval
- **WHEN** an action was approved at medium risk and a flight peak raises it to high before it runs
- **THEN** the earlier approval no longer counts, and it does not run until two different supervisors have approved it
