## ADDED Requirements

### Requirement: Grouping by type or owning system
The card with the IT components and MEC equipment in the technical view SHALL offer two groupings: by type, which is shown first, and by
owning system. By owning system, each system SHALL be one group with its IT components and MEC equipment together, and resources
without a system SHALL form the last group, named as such. Both groupings SHALL show the same resources with the same states, and the
filter by state SHALL work in both. The business view SHALL NOT change.

#### Scenario: Perimeter alarm as one group
- **WHEN** a person groups the sample airport by owning system
- **THEN** the perimeter alarm shows its fence controllers, fence sections and cameras in one group

#### Scenario: Airport loaded without systems
- **WHEN** no resource names an owning system and a person groups by it
- **THEN** all resources stand in the group "No system"

#### Scenario: Filter kept
- **WHEN** a person filters by abnormal and then changes the grouping
- **THEN** the abnormal resources are still the ones that stand out

### Requirement: A group in the side panel
The name of a group SHALL open the group in the side panel. A type SHALL be broken down by owning system, and a system by type. Each
part SHALL show its number of resources, how many of them are in each state, and the resources themselves with those in trouble
first, each a link to its own side panel. The panel SHALL say how many resources and how many systems or types there are in all. The states
SHALL follow the run while the panel is open.

#### Scenario: Cameras across systems
- **WHEN** a person opens the type Camera in a run of `camera-offline` after the camera has gone offline
- **THEN** the panel says that the cameras belong to 4 systems, and shows 1 abnormal camera under the perimeter alarm and none under the
  other systems

#### Scenario: From the group to a camera and back
- **WHEN** a person opens the abnormal camera from this panel and goes back
- **THEN** the panel shows the cameras by system again

#### Scenario: Resources without readings
- **WHEN** a resource of the group has no data in the run
- **THEN** it is counted as without data and not as normal

## MODIFIED Requirements

### Requirement: Resources without a data source
The technical view of the overview SHALL count the IT components and MEC equipment that no measuring point covers and that
have no other state in the run in a fold: grouped by type, in the fold of their lane, and grouped by owning system, in one fold below the
groups. It SHALL show all others in the chosen grouping, with "No data in this run" for those that a measuring point covers but that
have no state.

#### Scenario: Affected without a data source
- **WHEN** a failure affects a virtual machine, which no measuring point covers
- **THEN** it stands with the others and not in the fold

#### Scenario: Same count in both groupings
- **WHEN** a person changes the grouping
- **THEN** the number of resources in the folds stays the same in all
