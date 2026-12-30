## MODIFIED Requirements

### Requirement: Pages for the supervisor and the engineer
The web interface SHALL have a page for the supervisor of a shift, with the causes to confirm or to have checked, the actions
to approve, the other proposals, the open work of the engineers, the open incidents, maintenance windows and
fire alarm stops, and a page for the engineers on site, with the work orders, checks of a cause first, inspections,
follow-up work and the condition of equipment. The technical view of the overview SHALL show the load against limits,
cooling and the data sources. There SHALL be no separate pages for incidents and maintenance; their earlier addresses SHALL lead to the
supervisor and the engineer. The rights of a person SHALL be the same on every page. An engineer
SHALL begin with the engineer page, a supervisor with the supervisor page, and everybody else with the overview.

#### Scenario: Runbook drafted by the LLM
- **WHEN** the LLM has drafted a runbook and nobody has decided about it
- **THEN** the supervisor page shows its steps and its incident among the proposals, and a supervisor can accept or decline it there

#### Scenario: Result entered while the run is paused
- **WHEN** a run paused for the cause of an incident, and the result of the check is entered while nothing else waits
- **THEN** the run goes on

#### Scenario: Paused without anything to decide
- **WHEN** a run is paused and nothing waits for a decision any more
- **THEN** every page says what the run had paused for, or that somebody stopped it or ACO was restarted

#### Scenario: Engineer sent from the supervisor page
- **WHEN** a supervisor sends an engineer to check a cause while the run waits and nothing else waits for people
- **THEN** the run goes on, and the engineer page shows the work order

#### Scenario: Run waits for a result
- **WHEN** the time for a check is over
- **THEN** every page says so and leads to the engineer page, where the result can be entered

### Requirement: Proposals on the supervisor page
The supervisor page SHALL list in one card, "To approve", everything besides the causes and actions of the run that waits for a decision,
from any run, with the number that wait and one line for each: follow-up work, runbooks, reports and reference cases. Follow-up work that the LLM
proposes from several incidents SHALL be decided like that of a review, with the mark of the LLM and the same decision:
"Create the follow-up work" with an owner, chosen from the engineers (or, without any, from everybody who may do their work), and a due date, or "Not needed" with a
reason. The card SHALL stand below the causes and actions. The engineer page SHALL list the follow-up work already created, and
the reviews page the accepted reports and the review of every closed incident, with those of the run shown marked; the supervisor page SHALL show open incidents only.

#### Scenario: Work proposed by the LLM
- **WHEN** the LLM has proposed follow-up work from several closed incidents
- **THEN** it stands beside the work that reviews propose, and creating it with an owner makes it follow-up work of the engineer page

#### Scenario: Create the work
- **WHEN** a supervisor creates proposed follow-up work with an owner
- **THEN** it leaves the proposed list and appears in the follow-up work of the engineer page with that owner

#### Scenario: Not needed
- **WHEN** a supervisor marks proposed follow-up work as not needed with a reason
- **THEN** it leaves the proposed list and the reason is kept
