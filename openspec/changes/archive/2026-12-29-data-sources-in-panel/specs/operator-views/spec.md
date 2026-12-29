## MODIFIED Requirements

### Requirement: Data sources on the overview
The technical view of the overview SHALL say in one line how many data sources were read in the run shown and whether all
answer, and name the controllers that stopped answering and those with values in alarm, each a link to its side panel. The
line SHALL open, in the side panel, the measuring-point files that were read in the run, by protocol, each with its
controller, address and number of points, and SHALL count the files that were not read. For each listed file it SHALL show
the last exchange: the question and the answer as bytes or text, and each reading with its address, raw value, scale, value
and quality. The mark of the line SHALL lead to the help topic about data sources.

#### Scenario: After a run through measuring points
- **WHEN** a person opens Data sources in the technical view during or after a run of `protocols-quiet`
- **THEN** each of the eleven protocols shows its files that were read, each with the bytes of its last exchange and the
  readings made of them, and the panel says how many of the loaded files were not read

#### Scenario: Run that reads directly
- **WHEN** the run shown handed its data to ACO directly
- **THEN** the line says that data sources are not used in this run

## ADDED Requirements

### Requirement: Data source of a resource
The side panel of a resource that was read over a protocol in the run shown SHALL say through which protocol, controller and
address, when it was last read, and whether the controller stopped answering, and SHALL open the last question and answer
with only the readings of this resource. The side panel of a controller SHALL show the readings of all resources it answers
for, each a link to its resource. A resource that was not read over a protocol in the run SHALL have no such part.

#### Scenario: Conveyor behind a controller
- **WHEN** a person opens conveyor CV-T3-009 in a run of `protocols-quiet`
- **THEN** the panel says that it was read through Baggage controller 2 over OPC UA, with a link to that controller
