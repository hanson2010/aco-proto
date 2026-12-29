## MODIFIED Requirements

### Requirement: Problems among the data sources
The overview (technical view) SHALL show, without opening anything, the controllers that have not answered for three of their
intervals, at least a minute, and those with values whose alarm has not ended. The list of data sources SHALL show both
on their protocol and on their file, which come first. In the last exchange such values SHALL be marked as in alarm.

#### Scenario: Silent fence controller
- **WHEN** the north fence controller last answered 20 minutes ago and is read every 15 seconds
- **THEN** the overview says that it stopped answering, and its file says "no answer for 20 min"

#### Scenario: Hot server
- **WHEN** the processor temperature of host-a-03 has an alarm that has not ended
- **THEN** its file says "2 values in alarm" and the temperature is marked as in alarm
