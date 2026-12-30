# incident-review Specification

## Purpose

Turns each closed incident into a factual review and preventive records, so that the same fault
becomes less likely or is recognised sooner.

## Requirements

### Requirement: Automatic review
The system SHALL create a review when an incident closes, with its timeline, cause, possible
trigger, affected resources and actions.

#### Scenario: Configuration fault closes
- **WHEN** the configuration fault incident is closed after a verified rollback
- **THEN** a review lists the change, the first alert, the cause, the approval, the rollback and the recovery in time order

#### Scenario: Missing information
- **WHEN** an incident closes without a known trigger
- **THEN** the review states that the trigger is unknown

### Requirement: Traceable statements
The system SHALL link every fact in a review to the stored record it came from.

#### Scenario: Check a statement
- **WHEN** the user follows the link of a timeline entry
- **THEN** the original event, alert or action is shown

### Requirement: Response times
The system SHALL report the time from fault to first alert and from fault to verified recovery,
in simulated time.

#### Scenario: Known fault times
- **WHEN** a scenario starts a fault at minute 0, the first alert is at minute 1 and recovery is verified at minute 8
- **THEN** the review reports 1 minute to detect and 8 minutes to recover

#### Scenario: Unknown start of the fault
- **WHEN** the incident does not belong to a known simulated fault
- **THEN** the review counts from the first abnormal reading and states this

### Requirement: Preventive proposals
The system SHALL propose preventive records that fit the cause of the incident: inspection items,
change rules, reference cases, drill scenarios or capacity measures.

#### Scenario: Configuration fault
- **WHEN** the review of the configuration fault is created
- **THEN** an inspection item, a change rule and a reference case are proposed, each referring to the incident and the affected resource type

#### Scenario: No trigger
- **WHEN** the load-peak incident is reviewed
- **THEN** an inspection item, a capacity measure and a drill scenario are proposed, and no change rule

### Requirement: Human decision on preventive records
The system SHALL put a preventive proposal into effect only after a person with the right to accept it does so.

#### Scenario: Accepted reference case
- **WHEN** a person keeps the reference case and the same fault is replayed
- **THEN** the new incident refers to that reference case

#### Scenario: Rejected proposal
- **WHEN** a person rejects a proposal
- **THEN** it is kept with the reason and is not used in later incidents

#### Scenario: Same proposal again
- **WHEN** a repeated fault would produce a proposal that is already accepted
- **THEN** the existing record gains a reference to the new incident and no copy is created

### Requirement: Measured impact
The system SHALL state in each review how long the fault lasted and which resources and airport
services it affected.

#### Scenario: Flight displays affected
- **WHEN** the gateway that supplies the flight displays was abnormal for 7 minutes
- **THEN** the review names the flight displays as possibly affected and states 7 minutes

### Requirement: Unconfirmed conclusions marked
The system SHALL mark every conclusion in a review whose confidence is below the configured limit
and that no person has confirmed.

#### Scenario: Uncertain cause
- **WHEN** an incident closes with a cause below the limit that nobody confirmed
- **THEN** the review marks the cause as unconfirmed, and it cannot be kept as a reference case

### Requirement: Improvement list
The system SHALL list the follow-up work of each review with an owner, a due date and a state. The page of a review SHALL
show its follow-up work, where the owner can be changed. A review SHALL have no state: every closed incident can be reviewed at any time.
In the steps of the incident, the reference case SHALL count under the review only, and follow-up work under the follow-up only,
with what waits for approval or has no owner.

#### Scenario: Follow-up without an owner
- **WHEN** an incident has follow-up work that nobody owns
- **THEN** the last step of the incident gives the number of follow-ups without an owner

### Requirement: Readable export
The system SHALL export a review as a readable document in the chosen language.

#### Scenario: Export
- **WHEN** the user exports the review of the configuration fault in Chinese
- **THEN** the file contains the whole review in Chinese

#### Scenario: File exists
- **WHEN** the chosen file already exists
- **THEN** the export is refused and the file stays unchanged

### Requirement: Each review on its own page
The reviews page SHALL list the reviews, each with what it waits for, and open each on its own page
like an incident: the review document with its export, and what people decide about it. The reviews page SHALL show no
review document beside the list.

#### Scenario: Open a review
- **WHEN** a person clicks a review in the list
- **THEN** the page of that review opens, with a way back to the reviews

### Requirement: Reference case on the page of a review
The page of a review SHALL ask whether the incident is kept as a reference case, and say that later incidents with the same
cause and similar alerts then point to it and that it changes no scores and no runbooks. A reference case SHALL have no
follow-up work unless an owner or a due date is named. The list of reviews and the similar incidents of a later incident SHALL
mark reference cases.

#### Scenario: Kept
- **WHEN** a supervisor keeps an incident as a reference case and the same fault is replayed
- **THEN** the new incident marks it among its similar incidents, with unchanged scores
- **AND** the review waits for no owner because of it

#### Scenario: Other kinds
- **WHEN** a review proposes an inspection, rule change, drill or capacity item
- **THEN** the page of the review does not show it and says how much follow-up work waits on the supervisor page

### Requirement: Review document separates the reference case and work
The review document SHALL list the reference case apart from the other records, which stand under follow-up work decided on
the supervisor page.

#### Scenario: Export
- **WHEN** a review with a reference case and an inspection item is exported
- **THEN** the inspection is under the follow-up work and the reference case under its own heading
