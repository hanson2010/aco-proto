# safety-critical-scenarios Specification

## Purpose

Shows that ACO finds and explains faults in safety-critical systems and advises people, but leaves
every action to them.

## Requirements

### Requirement: Voltage dip across systems
The system SHALL provide a scenario in which a short voltage dip on one power supply stops part of
the baggage conveyors and a chiller, and switches a server room to its UPS.

#### Scenario: One incident for both domains
- **WHEN** the dip raises alerts in baggage handling, cooling and the server room
- **THEN** one incident names the power supply as the first-ranked cause and lists the affected systems of both domains

#### Scenario: Protected by the UPS
- **WHEN** the UPS keeps the server room running
- **THEN** its servers are shown as running on reserve power with the time left, not as failed

#### Scenario: UPS reserve runs low
- **WHEN** the normal supply does not return and the reserve time falls below its configured limit
- **THEN** the incident becomes P0 and all supervisors are notified

#### Scenario: Advice only
- **WHEN** a response is proposed
- **THEN** work orders list the order in which people should check and restart the systems, and ACO switches nothing

### Requirement: Overloaded power circuit
The system SHALL provide a scenario in which the load of the east pier's power circuit rises above its limit while the other
circuits stay below theirs, and SHALL advise people how to reduce the load. ACO SHALL switch nothing.

#### Scenario: One circuit beyond its limit
- **WHEN** the scenario is run
- **THEN** one P1 incident names the circuit as overloaded, and a work order lists the steps

#### Scenario: No forecast without chillers
- **WHEN** a measured circuit supplies no chiller
- **THEN** its present load is shown against its limit, and the output says that ACO cannot calculate a forecast for it

### Requirement: Separate power and equipment faults
The system SHALL NOT assign a fault to the power supply when other equipment on the same supply
works normally and the supply shows no abnormal reading.

#### Scenario: One conveyor stops
- **WHEN** one conveyor stops and the others on the same supply keep running
- **THEN** the power supply is not the first-ranked cause

### Requirement: Airfield lighting insulation
The system SHALL provide a scenario in which the insulation of an airfield lighting circuit falls
slowly and one lamp fails.

#### Scenario: Inspection between flights
- **WHEN** the decline is found
- **THEN** a work order suggests an inspection in the next quiet period of that runway and shows the estimated time left

#### Scenario: Limit reached
- **WHEN** the insulation falls below its safety limit
- **THEN** the incident becomes P0 and the work order asks for an immediate decision by people, without waiting for a quiet period

### Requirement: Regular lighting inspections
The system SHALL show airfield lighting inspections that are due or missed, by default once a day
for approach lights and three times a day for runway and taxiway lights.

#### Scenario: Missed inspection
- **WHEN** no approach light inspection was recorded for a day
- **THEN** it is shown as missed and users are notified

### Requirement: Boarding bridge interlock
The system SHALL provide a scenario in which the safety interlock of a boarding bridge reports a
fault while a flight is expected at its gate.

#### Scenario: Advice in both views
- **WHEN** the fault occurs
- **THEN** a work order asks people to secure and check the bridge, and the business view shows the affected flight and advice to assign another gate

#### Scenario: Attempt to clear the fault
- **WHEN** a supervisor asks ACO to reset the interlock or move the bridge
- **THEN** it is refused and recorded

### Requirement: Overheated UPS battery
The system SHALL provide a scenario in which the battery of a UPS slowly overheats and a fire alarm
follows in the same room.

#### Scenario: Found before the alarm
- **WHEN** the battery temperature passes its limit
- **THEN** an incident and a work order ask people to check the UPS, before any fire alarm

#### Scenario: Battery beyond its safety limit
- **WHEN** the battery temperature passes its safety limit
- **THEN** the incident becomes P0, all supervisors are notified and a work order asks them to decide about taking the battery out of service

#### Scenario: Possible cause of the alarm
- **WHEN** the fire alarm follows in the same room
- **THEN** its incident shows the hot battery as a possible cause that is not proven

#### Scenario: No cause to confirm
- **WHEN** a fire alarm panel opened an incident
- **THEN** no page, list or command asks a person to confirm its cause, and the incident names the panel that reported the alarm

### Requirement: Heat in a server room
The system SHALL read the air temperature and humidity of each server room and provide a scenario in which the cooling of one fails.

#### Scenario: Room heats up
- **WHEN** the temperature passes 27 °C
- **THEN** an incident names the climate sensor, which reports the heat, and a work order asks people to check the cooling of the room

#### Scenario: Room beyond its safety limit
- **WHEN** the temperature passes 35 °C
- **THEN** the incident becomes P0 and a work order asks people to restore the cooling or shut down servers in order

### Requirement: Camera status
The system SHALL read from the video recorder whether each camera is online and how many pictures per second it sends. It SHALL NOT
read pictures.

#### Scenario: Camera offline
- **WHEN** a camera at the fence goes offline
- **THEN** one incident names the camera, and a work order asks people to watch its area until it works again

### Requirement: Fire alarm has priority
The system SHALL stop proposing and running actions in an area with a fire alarm, and withdraw
those that are waiting, until a supervisor states that the alarm is over.

#### Scenario: Alarm during a waiting action
- **WHEN** a fire alarm is reported in the baggage hall while a conveyor switch waits for approval
- **THEN** the proposal is withdrawn, the reason is shown and no new one is made for that area

#### Scenario: End of the signal
- **WHEN** the panel no longer reports the alarm, but no supervisor has said that it is over
- **THEN** no action is proposed or carried out in that area

#### Scenario: Action being checked
- **WHEN** a fire alarm is reported while ACO checks an action in the area, and the action did not help
- **THEN** ACO does not undo it, and a work order asks people to decide

#### Scenario: Alarm source silent
- **WHEN** the fire alarm system stops sending data
- **THEN** its state is shown as unknown, engineers and supervisors are notified, and actions in its areas need the approval of two different people
