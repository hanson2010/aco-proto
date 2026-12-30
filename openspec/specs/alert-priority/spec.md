# alert-priority Specification

## Purpose

Puts the incidents that matter most to the airport first and informs the right people once, without
hiding anything.

## Requirements

### Requirement: Priority from airport impact
The system SHALL give each incident a priority from P0 to P3 based on the criticality of the
resources, the affected airport services and the use of the availability allowance.

#### Scenario: Strong signal, little effect
- **WHEN** a test server is at full load and no airport service depends on it
- **THEN** the incident has priority P3

#### Scenario: Weak signal, large effect
- **WHEN** a moderate delay affects the flight displays of a whole terminal
- **THEN** the incident has a higher priority than that of the test server

#### Scenario: Explained priority
- **WHEN** the user opens an incident
- **THEN** the reasons for its priority are shown

### Requirement: Dependent alerts suppressed
The system SHALL notify people of the incident and not separately of alerts that its cause explains.

#### Scenario: Gateway alerts
- **WHEN** the database is the cause of an incident and the gateway raises further alerts because of it
- **THEN** no new notification is sent, and the alerts are visible in the incident

### Requirement: Planned maintenance
The system SHALL send no notification for alerts on resources under announced maintenance, and
SHALL still record them.

#### Scenario: Fault outside the announced resources
- **WHEN** maintenance on one database is announced and an unrelated service fails
- **THEN** a notification is sent for that service

#### Scenario: Effect on another resource
- **WHEN** maintenance on a database is announced and a gateway that was not named becomes abnormal because of it
- **THEN** an incident is opened and a notification is sent for the gateway

#### Scenario: Maintenance ends
- **WHEN** the announced time ends and the resource is still abnormal
- **THEN** an incident is opened and a notification is sent

### Requirement: Chosen notifications
The system SHALL let each person choose the priorities, airport services and systems to be notified
about, in the business view or the technical view, and by default notify engineers and supervisors of P0 to P2.

#### Scenario: Only one service
- **WHEN** a duty manager chooses only incidents that affect the flight displays
- **THEN** no notification is sent to that duty manager about a conveyor

#### Scenario: Two languages
- **WHEN** an incident notifies two people who chose different languages
- **THEN** each receives the notification in their own language

#### Scenario: Nobody chose it
- **WHEN** a P0 or P1 incident matches nobody's choice
- **THEN** all supervisors are notified

### Requirement: Escalation
The system SHALL notify the supervisors when nobody accepts an incident within the time configured for its priority, and the
duty managers after the same time again. It SHALL notify the engineers of a new work order, the supervisors when it is overdue,
and the duty managers when it is overdue by the same time again. What reached the duty managers they SHALL be able to act on
in place of the supervisor. Admins are told of neither, unless they chose so.

#### Scenario: Nobody responds
- **WHEN** a P0 incident is not accepted in time
- **THEN** the supervisors are notified and the escalation is recorded

#### Scenario: Supervisors do not respond either
- **WHEN** the same time passes again
- **THEN** the duty managers are notified and can take charge of the incident, confirm its cause and approve its action

#### Scenario: Work order stays open
- **WHEN** a work order of two hours is still open after four hours
- **THEN** the engineers were told at first, the supervisors after two hours, and the duty managers can now close it or act on its incident

### Requirement: Repeated alerts combined
The system SHALL combine alerts of the same kind on the same resource into one, with their number
and the first and last time, also when the alert returns soon after it ended.

#### Scenario: Alert repeated 50 times
- **WHEN** the same alert arrives 50 times within an hour
- **THEN** one alert shows the number 50 with the first and last time, and one notification is sent

#### Scenario: Soon after the end
- **WHEN** the alert returns within the configured time after its incident was closed
- **THEN** that incident is opened again and no new one is created

#### Scenario: Much later
- **WHEN** it returns after that time
- **THEN** a new incident is created that refers to the earlier one

### Requirement: Unstable alerts
The system SHALL show an alert that keeps starting and ending as one unstable alert.

#### Scenario: Value around its limit
- **WHEN** a metric crosses its limit 10 times within 10 minutes
- **THEN** one alert is shown as unstable and one notification is sent

### Requirement: One alert for a failed connection
The system SHALL raise one alert for a failed connection and not one for each resource behind it: on the controller when only
what it answers for is silent, and on the switch that connects ACO when nothing read through measuring points arrives any more.

#### Scenario: Controller stops answering
- **WHEN** a controller of 12 conveyors stops answering while others still answer
- **THEN** one alert names the controller, and the 12 conveyors are shown as unknown

#### Scenario: Nothing answers
- **WHEN** no controller answers any more
- **THEN** one alert names the switch that connects ACO, and the overview says to check the connection there

### Requirement: Nothing important is hidden
The system SHALL notify people again when a combined or suppressed alert becomes more urgent or
concerns a safety-critical resource for the first time.

#### Scenario: Higher priority
- **WHEN** an open P2 incident becomes P0
- **THEN** a new notification is sent

#### Scenario: Reason for suppression
- **WHEN** a person opens a suppressed alert
- **THEN** the original alerts and the reason for suppressing them are shown

### Requirement: Visible noise reduction
The system SHALL show for each incident and period the number of alerts received, of alerts after
combining, of incidents and of notifications sent.

#### Scenario: Configuration fault
- **WHEN** the configuration fault has raised 12 different alerts
- **THEN** 12 alerts, 1 incident and 1 notification for each notified person are shown, and escalations are
  counted separately
