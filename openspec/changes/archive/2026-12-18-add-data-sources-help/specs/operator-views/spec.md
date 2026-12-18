## ADDED Requirements

### Requirement: Data sources on the maintenance page
The maintenance page SHALL list, as the last card of its left column, the loaded measuring-point files by protocol, each
with its controller, address and number of points, and the number of files that were read in the run shown. For each file
read in that run it SHALL show the last exchange: the question and the answer as bytes or text, and each reading with its
address, raw value, scale, value and quality. The mark of the card SHALL lead to the help topic about data sources.

#### Scenario: After a run through measuring points
- **WHEN** a person opens the maintenance page of a run of `protocols-quiet`
- **THEN** each of the eleven protocols shows how many of its files were read, and each read file shows the bytes of its
  last exchange and the readings made of them

#### Scenario: Run that reads directly
- **WHEN** the run shown handed its data to ACO directly
- **THEN** the card lists the files and says that nothing was read over the network in this run
