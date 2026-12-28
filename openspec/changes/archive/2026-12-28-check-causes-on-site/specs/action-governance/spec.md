## ADDED Requirements

### Requirement: Check of a cause on site
The system SHALL let a user send staff to check a cause on site while the cause of an open incident needs a person. This SHALL
create one work order, or turn the open one that asks to look for the cause into it. The run SHALL go on and stop once for
the result after the configured time, 15 simulated minutes, also when its scenario has ended. The result SHALL confirm the
cause, confirm another one, or rule it out; then the next calculated cause SHALL be checked, if one is left.

#### Scenario: Cause confirmed on site
- **WHEN** the staff state that the checked resource is the cause
- **THEN** it is confirmed in their name, and ACO proposes its action, which needs the same approvals as any other

#### Scenario: Cause ruled out
- **WHEN** the staff state that it is not the cause and the real one is not known
- **THEN** no action for it is proposed, and a work order to check the next calculated cause is created without another stop

#### Scenario: Result before the time is over
- **WHEN** the staff confirm the cause while the run goes on and an action for it waits for approval
- **THEN** the run stops for the approval
