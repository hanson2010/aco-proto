# incident-correlation Specification

## Purpose

Turns a burst of related alerts into one incident that names the most likely cause, shows the
evidence for it, and says when a person must confirm it.

## Requirements

### Requirement: Detection against normal behaviour
The system SHALL raise an alert when a metric stays outside its own normal range.

#### Scenario: Lasting change
- **WHEN** a response time stays well above its normal range for the configured duration
- **THEN** one alert is raised for that metric

#### Scenario: Single spike
- **WHEN** one value is outside the normal range and the next values are normal
- **THEN** no alert is raised

#### Scenario: Regular daily pattern
- **WHEN** a load rises at the hour when it rises every day and stays within its usual range for that hour
- **THEN** no alert is raised

#### Scenario: Too little history
- **WHEN** a metric does not yet have enough history for a normal range
- **THEN** its fixed limit is used and any alert states this

### Requirement: One incident per fault
The system SHALL group alerts into one incident when they are close in time and their resources are
connected by a failure path or a direct common cause.

#### Scenario: Burst from one fault
- **WHEN** the configuration fault scenario raises its 12 alerts
- **THEN** one incident contains all 12

#### Scenario: Unrelated faults
- **WHEN** two resources with no failure path between them and no direct cause in common raise alerts at the same time
- **THEN** two incidents are created

#### Scenario: Repeated alert
- **WHEN** an alert that is already part of an open incident is raised again
- **THEN** its count increases and no new incident is created

### Requirement: Ranked causes with evidence
The system SHALL list at most three candidate causes for each incident, in order, each with the
metrics, logs, traces, alerts, changes and failure paths that support it.

#### Scenario: Cause is not the loudest resource
- **WHEN** the gateway has the most alerts but the database became abnormal first and explains the others
- **THEN** the database is ranked first and the gateway is shown as affected

#### Scenario: Several kinds of evidence
- **WHEN** the configuration fault has been analysed
- **THEN** the first-ranked cause is supported by at least one metric, one log entry, one failure path and one change

#### Scenario: Evidence can be traced
- **WHEN** the user opens a candidate cause
- **THEN** every evidence item refers to a stored record

### Requirement: Failed, empty and normal results kept apart
The system SHALL distinguish a query that failed, a query that found nothing and a query that found
normal values, and treat only the last one as a sign of health.

#### Scenario: Log query fails
- **WHEN** the logs of a service cannot be read during an analysis
- **THEN** the incident lists the logs as not available, and the confidence of no cause rises because of it

#### Scenario: No matching log entry
- **WHEN** the logs were read and contain no error
- **THEN** the incident states the source and time window that were searched, and does not call the service healthy for this reason

### Requirement: Evidence counted once
The system SHALL count the same observation only once as evidence, however often or in whatever form
it is read.

#### Scenario: Same reading twice
- **WHEN** one metric reading is found by two queries
- **THEN** it is listed once and the confidence is the same as with one query

### Requirement: Unknown cause allowed
The system SHALL state that the cause is unknown when no candidate has enough evidence, with what is
known, what is missing and the next check that would help.

#### Scenario: Too little evidence
- **WHEN** only one metric is abnormal and the logs and traces are not available
- **THEN** the cause is shown as unknown, no repair action is proposed, and the incident names the next check

### Requirement: Cause and trigger kept apart
The system SHALL report the change that may have triggered an incident separately from the
resource that caused it.

#### Scenario: Change before the fault
- **WHEN** the database was changed shortly before it became abnormal
- **THEN** the database is the cause and the change is shown as the possible trigger

#### Scenario: No change
- **WHEN** the load-peak scenario is run
- **THEN** the incident states that no change was recorded and which change sources were checked

#### Scenario: Change source not available
- **WHEN** the record of changes could not be read for the incident's time window
- **THEN** the incident states that changes are unknown, not that there were none

#### Scenario: Unrelated change
- **WHEN** the only recent change is on a resource with no failure path to the alerting resources
- **THEN** it is not shown as the possible trigger

### Requirement: Human confirmation at low confidence
The system SHALL mark an incident as needing human confirmation when the confidence of its
first-ranked cause is below the configured limit.

#### Scenario: Two similar candidates
- **WHEN** the evidence does not separate two candidates and the confidence is below the limit
- **THEN** the incident is marked as needing confirmation and shows both candidates

#### Scenario: Person confirms the cause
- **WHEN** a supervisor confirms a candidate
- **THEN** the incident records the cause, the user and the time

### Requirement: Calculated cause
The system SHALL show, for an open incident whose cause a person has to confirm, the cause that the ranking and similar
earlier incidents together point to, with its score and reasons. Only earlier incidents SHALL count whose cause a person
confirmed or where an action was verified. The calculated cause SHALL NOT change the ranking, its confidence or what ACO may do.

#### Scenario: Earlier incidents point to the second cause
- **WHEN** two causes have similar scores and people confirmed the second one in similar earlier incidents
- **THEN** the second one is shown as the calculated cause, with the numbers of those incidents, and the ranking is unchanged

#### Scenario: No earlier incident
- **WHEN** no similar earlier incident has a known cause
- **THEN** the first-ranked cause is shown, with the statement that only the ranking counts

### Requirement: Prompt detection
The system SHALL open an incident within 2 minutes of the start of a fault that raises alerts, in
simulated time, when the affected readings arrive every 15 seconds or more often.

#### Scenario: Configuration fault
- **WHEN** the configuration fault starts at minute 0
- **THEN** its incident is open with ranked causes no later than minute 2

### Requirement: Fixed analysis window
The system SHALL record the time window of each incident and use only data from that window, and
the normal ranges that applied at its start, to rank causes.

#### Scenario: Repeated analysis
- **WHEN** an incident is analysed again after newer data has arrived
- **THEN** the causes, their order and their confidence are unchanged

### Requirement: Similar past incidents
The system SHALL show earlier incidents with a similar cause and symptoms, and state what they
have in common and whether their cause was confirmed against the ranking, confirmed in agreement with
it, or not confirmed.

#### Scenario: Known fault returns
- **WHEN** the configuration fault occurs after an earlier one was closed
- **THEN** the new incident refers to the earlier one and its recovery action

#### Scenario: New kind of fault
- **WHEN** no earlier incident is similar
- **THEN** the incident states that none was found

#### Scenario: Earlier cause only agreed
- **WHEN** the earlier incident's cause was confirmed by choosing the first-ranked candidate
- **THEN** the new incident shows that the earlier cause agreed with the ranking

### Requirement: Missing data
The system SHALL raise an alert when a resource stops sending data that is expected from it, and
SHALL NOT show that resource as healthy.

#### Scenario: Resource goes silent
- **WHEN** no reading arrives from a resource for three expected intervals
- **THEN** a missing-data alert is raised and the state of the resource is shown as unknown

### Requirement: Evidence against a candidate
The system SHALL list for each candidate cause the stored records that argue against it: that it
became abnormal after a resource it would affect, and the alerting resources it cannot affect. The
evidence against SHALL NOT change the ranking or the confidence.

#### Scenario: Became abnormal later
- **WHEN** the database is a candidate and became abnormal after the core service that depends on it
- **THEN** the database's evidence against names the core service, both times and the core service's alerts

#### Scenario: Nothing against
- **WHEN** no record argues against the first-ranked candidate
- **THEN** the incident states that no evidence against was found

### Requirement: Ruled-out resources
The system SHALL list the resources that the analysis considered as a common cause and ruled out
because their readings in the window were present, of good quality and normal, each with the
readings. A resource whose readings are missing or bad SHALL NOT be ruled out.

#### Scenario: Common cause with normal readings
- **WHEN** a power circuit feeds two alerting conveyors and its readings stayed normal
- **THEN** the circuit is listed as ruled out with its readings

#### Scenario: Readings missing
- **WHEN** that circuit sent no readings in the window
- **THEN** it is not listed as ruled out

### Requirement: Agreement with the ranking
The system SHALL record with each confirmed cause whether the person chose the first-ranked candidate,
another candidate or a resource outside the list, as ranked by the newest analysis at that moment.

#### Scenario: Person chooses the second candidate
- **WHEN** a supervisor confirms the second-ranked candidate
- **THEN** the confirmation is recorded as another candidate, with the user and the time

#### Scenario: Later analysis
- **WHEN** the incident is analysed again after the confirmation and the ranking changes
- **THEN** the recorded agreement stays as it was
