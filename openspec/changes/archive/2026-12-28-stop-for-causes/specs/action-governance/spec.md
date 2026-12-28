## MODIFIED Requirements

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
