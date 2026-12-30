# action-governance Specification

## Purpose

Controls how ACO moves from a known cause to a recovery action, so that each action is limited,
approved by a person with the right to do so where required, checked afterwards and fully recorded.

## Requirements

### Requirement: Risk tiers
The system SHALL assign every action a tier: T1 runs without approval unless its evaluated risk
requires one, T2 runs after the
required approval, and T3 is only ever advice with a work order.

#### Scenario: Low-risk IT action
- **WHEN** a T1 runbook restarts one unresponsive simulated process and advice-only mode is off
- **THEN** it runs without approval and is recorded

#### Scenario: T1 on airport equipment
- **WHEN** a T1 runbook targets a baggage conveyor
- **THEN** the action is raised to T2 and waits for approval

### Requirement: Advice-only mode
The system SHALL start in advice-only mode, in which no action except creating a work order runs,
until an admin turns the mode off.

#### Scenario: Approval in advice-only mode
- **WHEN** a person approves a T2 action while advice-only mode is on
- **THEN** the action does not run and the user is told why

#### Scenario: Mode is turned off
- **WHEN** an admin turns the mode off
- **THEN** the admin and time are recorded, and T3 actions still cannot run

### Requirement: Rehearsal before action
The system SHALL rehearse every T1 or T2 action that changes a resource on a separate copy of the
simulation, and refuse to run it unless the rehearsal meets the success check.

#### Scenario: Rehearsal succeeds
- **WHEN** a rollback restores the response time in the rehearsal
- **THEN** the proposal shows the rehearsal result and can be approved

#### Scenario: Rehearsal fails
- **WHEN** the rehearsal does not meet the success check
- **THEN** the action cannot run and a work order is created with the rehearsal result

### Requirement: Explained proposals
The system SHALL show the cause, steps, target resources, affected resources, risk tier and undo
step of every proposed action.

#### Scenario: Configuration rollback
- **WHEN** the configuration fault incident has a confirmed or sufficiently certain cause and a possible triggering change
- **THEN** a configuration rollback is proposed with all of these details

#### Scenario: Load peak
- **WHEN** an incident has no triggering change and is caused by too much load
- **THEN** no configuration rollback is proposed, and a work order advises adding capacity or moving load

#### Scenario: No matching runbook
- **WHEN** no runbook matches an incident
- **THEN** a work order is created that states this

### Requirement: Approval before action
The system SHALL run a T2 action only after a person with the right to approve it approves that exact action.

#### Scenario: Not approved
- **WHEN** a T2 action without approval is asked to run
- **THEN** it is refused and the refusal is recorded

#### Scenario: Targets changed after approval
- **WHEN** the target resources differ from those that were approved
- **THEN** the action is refused and a new approval is required

#### Scenario: Cause not confirmed
- **WHEN** the incident still needs human confirmation of its cause
- **THEN** no action can be approved or run for it

#### Scenario: Rejected
- **WHEN** a person rejects an action with a reason
- **THEN** the action never runs, the reason is recorded and a work order is created

### Requirement: Safety-critical systems receive advice only
The system SHALL treat every action that targets a safety-critical resource as T3 and never
execute it.

#### Scenario: Runbook claims a lower tier
- **WHEN** a T1 or T2 runbook targets a safety-critical power circuit
- **THEN** the proposal is shown as T3 and a work order is created

#### Scenario: Attempt to run a T3 action
- **WHEN** a supervisor tries to approve or run a T3 action
- **THEN** it is refused and the refusal is recorded

### Requirement: Limited number of targets
The system SHALL refuse an action whose number of target resources exceeds its runbook's limit.

#### Scenario: Too many targets
- **WHEN** a runbook with a limit of 2 resources would act on 3
- **THEN** the action is refused and a work order is created

#### Scenario: Whole group
- **WHEN** an action would restart all instances of a service or stop a whole sorting line at once
- **THEN** it is refused whatever the runbook's limit is

### Requirement: Simulated execution only
The system SHALL execute actions only against a running simulated scenario.

#### Scenario: Resource outside the simulation
- **WHEN** an action targets a resource that is not part of the running scenario
- **THEN** it is refused and the refusal is recorded

### Requirement: Time for a decision
The system SHALL stop the clock of a simulated run while an action waits for approval, until a person lets the run go on.
Where a run is started so, and ACO may act, it SHALL also stop once for each incident whose cause a person has to confirm:
when its alerts have settled, or for an unknown cause when its analysis window is over.

#### Scenario: Approval during a run
- **WHEN** an action waits for approval and the user approves it and lets the run go on
- **THEN** the run continues from the same moment and the action runs

#### Scenario: Late decision
- **WHEN** the user lets the run go on for 3 minutes without a decision
- **THEN** the fault continues for 3 minutes, the run stops again and the action can still be approved

#### Scenario: Unknown cause without an action
- **WHEN** a run that stops for causes reaches the end of the analysis window of an incident with an unknown cause
- **THEN** the run stops, names the incident and shows its calculated cause

#### Scenario: Going on without confirming
- **WHEN** the user lets this run go on without confirming the cause
- **THEN** the run does not stop again for the cause of that incident

#### Scenario: Interrupted and not interrupted
- **WHEN** a run is stopped and continued without any action
- **THEN** its incidents are the same as without the stop

### Requirement: Check of a cause on site
The system SHALL let a supervisor send an engineer to check a cause on site while the cause of an open incident needs a person. This SHALL
create one work order, or turn the open one that asks to look for the cause into it. The run SHALL go on and stop once for
the result after the configured time, 15 simulated minutes, also when its scenario has ended. The result SHALL confirm the
cause, confirm another one, or rule it out; then the next calculated cause SHALL be checked, if one is left.

#### Scenario: Cause confirmed on site
- **WHEN** the engineer states that the checked resource is the cause
- **THEN** it is confirmed in the name of the engineer, and ACO proposes its action, which needs the same approvals as any other

#### Scenario: Cause ruled out
- **WHEN** the engineer states that it is not the cause and the real one is not known
- **THEN** no action for it is proposed, and a work order to check the next calculated cause is created without another stop

#### Scenario: Result before the time is over
- **WHEN** the engineer confirms the cause while the run goes on and an action for it waits for approval
- **THEN** the run stops for the approval

### Requirement: No repeated execution
The system SHALL execute an approved action at most once.

#### Scenario: Second request
- **WHEN** an action that has already run is asked to run again
- **THEN** it is refused and the first result is shown

### Requirement: Verified recovery
The system SHALL mark an action as successful only when its success check holds after the
waiting period.

#### Scenario: Service recovers
- **WHEN** the gateway response time is back in its normal range throughout the final check
- **THEN** the action is marked as verified and the incident is closed

#### Scenario: Service does not recover
- **WHEN** the success check fails after the waiting period
- **THEN** the undo step runs, the incident stays open and a work order is created

#### Scenario: Undo fails
- **WHEN** the undo step does not complete
- **THEN** the incident is marked as urgent and no further action runs on those resources until a person clears it

### Requirement: Complete action record
The system SHALL record who or what took each step, when, why, on which resources and with what
result, and SHALL offer no way to change or delete those records.

#### Scenario: Explain a past action
- **WHEN** the user opens a finished action
- **THEN** its proposal, approval, execution, check and result are shown in order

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
