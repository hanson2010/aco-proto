# collection-protocols Specification

## Purpose

Reads IT components and MEC equipment over the protocols that are usual for them, without ever writing.

## Requirements

### Requirement: Further protocols
The system SHALL read measuring points over OPC UA, SNMP, IPMI, Redfish, Prometheus, JDBC/PostgreSQL, REST and MQTT, and receive
metrics over OTLP.

#### Scenario: All protocols at once
- **WHEN** `protocols-quiet` runs
- **THEN** every measuring point gives a reading at each of its intervals, and no incident is opened

### Requirement: Only reading
The system SHALL refuse and record every request that does more than log in and read, before it is sent.

#### Scenario: A request that writes
- **WHEN** a request would change a value, a device or a database
- **THEN** it is refused, recorded and not sent

### Requirement: Counters
The system SHALL store the growth of a counter per unit of time, and no reading when the counter began again.

#### Scenario: A device starts again
- **WHEN** a counter is lower than before
- **THEN** this look gives no reading, and the next one gives a correct rate

### Requirement: Quality of a value
The system SHALL store a value as bad or uncertain when its controller says so, and SHALL not judge equipment by bad values.

#### Scenario: A broken sensor
- **WHEN** `protocols-sensor` runs
- **THEN** one incident states that usable data is missing and that the cause is unknown, although the value is far above its limit

### Requirement: Faults of an interface
The system SHALL continue to read all other controllers when one is silent, refuses the login or sends something unusable,
and read it again when the fault ends.

#### Scenario: Short faults
- **WHEN** `protocols-faulty` runs
- **THEN** only the readings of the faulty interfaces are missing for that time, and no incident is opened

#### Scenario: Login refused
- **WHEN** a service refuses the login but goes on writing logs
- **THEN** one incident names it as best candidate and states that the cause is unknown

### Requirement: Last exchange
The system SHALL keep, for each run and measuring-point file, the last question that it sent for readings, the answer,
the time, and the readings made of them with their raw values. Logins SHALL be replaced by as many stars in the kept bytes. Questions and
answers longer than 4 KB SHALL be kept only to that length.

#### Scenario: SNMP community
- **WHEN** a switch is read over SNMP with the community `aco-read`
- **THEN** the kept question shows `********` in place of the community

#### Scenario: Run that reads directly
- **WHEN** a scenario runs without `"through_points": true`
- **THEN** no exchange is kept for it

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
