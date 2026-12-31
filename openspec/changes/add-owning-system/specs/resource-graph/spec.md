## ADDED Requirements

### Requirement: Owning system
The system SHALL record for an IT component or MEC equipment at most one owning system, chosen from a list in the catalogue that names
each system in every supported language. The owning system SHALL be optional, SHALL be shown with the other properties of the
resource, and SHALL NOT influence how failures spread or how causes are found.

#### Scenario: Camera of the perimeter alarm
- **WHEN** a camera at the fence that names the perimeter alarm as its system is shown in Chinese
- **THEN** its owning system is given as 围界报警系统

#### Scenario: Unknown system
- **WHEN** a resource is loaded that names a system missing from the list
- **THEN** loading is refused, nothing is saved, and the message names the resource and the system

#### Scenario: Place with a system
- **WHEN** an area, a room or an airport service is loaded with an owning system
- **THEN** loading is refused and the message names it and the field

#### Scenario: Device without a system
- **WHEN** a camera without an owning system is loaded
- **THEN** it is accepted

## MODIFIED Requirements

### Requirement: Finding resources
The system SHALL let the user list resources by type, domain, location, criticality, owning system or tag, alone
or combined.

#### Scenario: Combined filter
- **WHEN** the user asks for MEC resources in terminal T3 with criticality P0
- **THEN** only resources that meet all three conditions are listed

#### Scenario: Cameras of one system
- **WHEN** the user asks for cameras of the security screening system
- **THEN** only the cameras that belong to it are listed

#### Scenario: Unknown system asked for
- **WHEN** the user asks for a system that is not in the list
- **THEN** the request is refused and the message names the systems that exist
