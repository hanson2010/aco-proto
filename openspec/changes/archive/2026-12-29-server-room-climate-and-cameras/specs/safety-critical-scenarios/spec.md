## ADDED Requirements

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
