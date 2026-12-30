## MODIFIED Requirements

### Requirement: Support for proposing actions
The system SHALL let the LLM suggest an existing runbook with its targets, or draft a new runbook,
and apply every check of `action-governance` and `action-risk` to the suggestion. For a closed incident it SHALL propose no action.

#### Scenario: Closed incident
- **WHEN** a supervisor asks for a runbook for a closed incident
- **THEN** the LLM drafts one or names the existing one that fits, and no action is proposed

#### Scenario: Existing runbook
- **WHEN** the LLM suggests a runbook that would otherwise run without approval
- **THEN** the action still needs the approval of a supervisor

#### Scenario: New runbook
- **WHEN** the LLM drafts a new runbook
- **THEN** it cannot be used until a supervisor has accepted it and it has passed the checks for runbooks

#### Scenario: Accepted runbook
- **WHEN** a supervisor accepts a drafted runbook
- **THEN** it is kept in the database and no file of the installation is written, and a supervisor can remove it again

#### Scenario: Safety-critical resource
- **WHEN** the LLM suggests an action on a safety-critical resource
- **THEN** only advice and a work order result

### Requirement: Draft reports
The system SHALL let the LLM write reports on one incident or on all since a date in the airport
view or the technical view, with all figures taken from stored results and marked as written by the LLM. A report SHALL need no approval.

#### Scenario: Both views
- **WHEN** reports on the same incident are requested in both views
- **THEN** both contain the same figures, and the report in the business view explains the effect on flights and passengers first

#### Scenario: Wrong figure
- **WHEN** a draft contains a figure that differs from the stored result
- **THEN** the draft is refused and the difference is shown
