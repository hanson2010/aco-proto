# equipment-data Specification

## Purpose

Turns the readings of airport equipment into the same form as IT data, so that both domains can be
analysed together and new equipment is added by description only.

## Requirements

### Requirement: Measuring point tables
The system SHALL read from a table, for each measuring point, its resource, metric, address, unit,
scale, valid range and reading interval.

#### Scenario: Scaled reading
- **WHEN** a point has a scale of 0.1 and the unit A, and the equipment returns 152
- **THEN** a motor current of 15.2 A is stored for the resource of that point

#### Scenario: Value outside the valid range
- **WHEN** a temperature point with a valid range of -40 to 150 °C returns 3276.7
- **THEN** the value is stored as bad quality and raises no alert about the temperature

#### Scenario: Faulty table
- **WHEN** a table names a resource that is not in the catalogue or uses one address twice
- **THEN** loading is refused, the message names the point, and the previous table stays in use

### Requirement: New equipment by description
The system SHALL accept a new equipment system that uses a supported protocol by adding only its
resource types, measuring points, failure modes and runbooks.

#### Scenario: Escalators are added
- **WHEN** these descriptions are added for escalators to a system that so far knew only conveyors
- **THEN** escalators are monitored and analysed without a change to ACO's code

### Requirement: Supported protocols
The system SHALL read equipment over Modbus TCP and BACnet/IP, and allow further protocols to be
added without changing analysis, alerting or actions.

#### Scenario: Two protocols
- **WHEN** a conveyor is read over Modbus TCP and an escalator over BACnet/IP
- **THEN** the readings of both have the same form

### Requirement: Read-only connection
The system SHALL NOT send any command or changed value to equipment through the connection used
for reading.

#### Scenario: Write attempt
- **WHEN** any part of ACO tries to write to a measuring point
- **THEN** it is refused and recorded

#### Scenario: Address outside the simulation
- **WHEN** a table contains the network address of another computer
- **THEN** loading is refused, because only simulated equipment may be read

### Requirement: Equipment independent of ACO
The system SHALL leave the control of equipment to the equipment's own controllers, so that a
failure of ACO does not change how the equipment runs.

#### Scenario: ACO stops
- **WHEN** ACO is stopped while the simulated conveyor is running
- **THEN** the conveyor keeps running as before

### Requirement: Lost connection
The system SHALL keep readings at the collection point for up to 72 hours while the connection to
ACO is lost, and deliver them with their original times afterwards.

#### Scenario: Connection returns
- **WHEN** the connection returns after 2 hours
- **THEN** the readings of those 2 hours are added once each, with their original times and marked as late

#### Scenario: Old abnormal reading
- **WHEN** a late reading is abnormal but the latest readings are normal
- **THEN** it is shown in the history and no notification is sent

#### Scenario: Longer than 72 hours
- **WHEN** the connection is lost for longer
- **THEN** the oldest readings are dropped first and the gap is shown as missing data
