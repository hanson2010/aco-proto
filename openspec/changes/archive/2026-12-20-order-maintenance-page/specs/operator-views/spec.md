## ADDED Requirements

### Requirement: Fire alarm stops on the maintenance page
The maintenance page SHALL show the areas where a fire alarm stops ACO's actions, each with the open incidents that its
alarm panels raised, and list areas without an alarm in a fold. Its right column SHALL show, in this order, fire alarm
stops, inspections, follow-up work and maintenance windows.

#### Scenario: Alarm in an area
- **WHEN** a fire alarm panel reports an alarm
- **THEN** the card shows the area with the incident of the alarm, and the overview banner links to that incident

#### Scenario: No alarm
- **WHEN** no area has an alarm or waits for an admin
- **THEN** the card says that ACO may act in every area and lists the watched areas in a fold
