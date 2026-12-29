## ADDED Requirements

### Requirement: Who speaks for whom
The list of data sources SHALL have a view, by the loaded measuring points, of the IT components and MEC equipment that answer for others, with those others; those that another one answers for; those that answer only for themselves; and those
that no measuring point covers, apart by whether metrics are defined for their type. Each SHALL be a link to its side panel.

#### Scenario: Baggage controller
- **WHEN** a person opens the view with the sample airport
- **THEN** Baggage controller 1 stands among those that speak for others, with its four conveyors and its sorter

### Requirement: Resources without a data source
The technical view of the overview SHALL count the IT components and MEC equipment that no measuring point covers and that
have no other state in the run in a fold of their lane, and SHALL show all others by type, with "No data in this run" for
those that a measuring point covers but that have no state.

#### Scenario: Affected without a data source
- **WHEN** a failure affects a virtual machine, which no measuring point covers
- **THEN** it stands with the others and not in the fold
