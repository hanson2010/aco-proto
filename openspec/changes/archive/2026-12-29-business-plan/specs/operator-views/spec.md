## ADDED Requirements

### Requirement: Plan without technical devices
The plan of the business view SHALL keep the drawing of the technical view, and show places, aircraft and what passengers and bags
use. It SHALL show another device only when an airport service is hurt through it. Rooms with only technical devices SHALL NOT open
a plan.

#### Scenario: Quiet pier
- **WHEN** no service is in trouble and a person opens the east pier in the business view
- **THEN** its gates, boarding bridges and flight displays are shown, and no wireless access points, cameras or controllers

#### Scenario: Server room
- **WHEN** a person clicks server room A in the business view
- **THEN** the side panel of the room opens and not its plan
