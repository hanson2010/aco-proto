## MODIFIED Requirements

### Requirement: Camera status
The system SHALL read from the video recorder of each camera whether the camera is online and how many pictures per second it sends. It
SHALL NOT read pictures. The sample airport SHALL have cameras of at least four owning systems. Its cameras at the fence SHALL serve
perimeter protection.

#### Scenario: Camera offline
- **WHEN** a camera at the fence goes offline
- **THEN** one incident names the camera, and a work order asks people to watch its area until it works again

#### Scenario: Service behind the camera
- **WHEN** a camera at the fence goes offline and the fence sections still detect intrusions
- **THEN** perimeter protection is at risk because of this camera, and not failed

#### Scenario: Cameras of other systems
- **WHEN** the camera at the fence is offline and the cameras of the other systems answer
- **THEN** these are shown as normal, not as without data
