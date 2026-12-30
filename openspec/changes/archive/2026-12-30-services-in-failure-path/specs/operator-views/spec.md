## MODIFIED Requirements

### Requirement: Failure path diagram
The system SHALL show the resources of an incident as a diagram with the suspected cause, the
affected resources and the direction in which the failure spread. Every affected airport service SHALL be in the diagram
or named below it. One that fails or did not work for a while SHALL have a box of its own with its downtime; several that are
only at risk can share a box, which lists them on a click. The flights and passengers behind the services SHALL stand below the diagram. The incident page
SHALL NOT list the services a second time.

#### Scenario: Voltage dip
- **WHEN** the incident of the voltage dip is opened
- **THEN** the diagram leads from the power supply to baggage handling, cooling and the server room

