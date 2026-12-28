## RENAMED Requirements

- FROM: `### Requirement: Data sources on the maintenance page`
- TO: `### Requirement: Data sources on the overview`
- FROM: `### Requirement: Proposed work on the maintenance page`
- TO: `### Requirement: Proposed work on the supervisor page`
- FROM: `### Requirement: Fire alarm stops on the maintenance page`
- TO: `### Requirement: Fire alarm stops on the supervisor page`

## MODIFIED Requirements

### Requirement: Pages for the supervisor and the engineer
The web interface SHALL have a page for the supervisor of a shift, with the causes to confirm or to have checked, the actions
to approve, the work that reviews propose, the open work of the staff, the incidents of the run, maintenance windows and
fire alarm stops, and a page for the engineers on site, with the work orders, checks of a cause first, inspections,
follow-up work and the condition of equipment. The technical view of the overview SHALL show the load against limits,
cooling and the data sources. There SHALL be no separate pages for incidents and maintenance; their earlier addresses SHALL lead to the
supervisor and the engineer. The rights of a person SHALL be the same on every page.

#### Scenario: Staff sent from the supervisor page
- **WHEN** a user sends staff to check a cause while the run waits and nothing else waits for people
- **THEN** the run goes on, and the engineer page shows the work order

#### Scenario: Run waits for a result
- **WHEN** the time for a check is over
- **THEN** every page says so and leads to the engineer page, where the result can be entered

### Requirement: Data sources on the overview
The technical view of the overview SHALL list, as the last card of its right column, the measuring-point files that were read in the
run shown, by protocol, each with its controller, address and number of points, and SHALL count the files that were not
read. For each listed file it SHALL show the last exchange: the question and the answer as bytes or text, and each reading
with its address, raw value, scale, value and quality. The mark of the card SHALL lead to the help topic about data sources.

#### Scenario: After a run through measuring points
- **WHEN** a person opens the technical view during or after a run of `protocols-quiet`
- **THEN** each of the eleven protocols shows its files that were read, each with the bytes of its last exchange and the
  readings made of them, and the card says how many of the loaded files were not read

#### Scenario: Run that reads directly
- **WHEN** the run shown handed its data to ACO directly
- **THEN** the card lists no files and says that no exchanges were kept for this run

### Requirement: Compact condition card
The condition card of the engineer page SHALL list, worst first and one line each, the watched machines whose
condition is below 0.9, or unknown for a reason other than standing still, that have an estimated time until their limit, or that have an open incident, each
with its open incidents. It SHALL count the other watched machines in a fold that lists them in the same form.

#### Scenario: Most machines in good condition
- **WHEN** 27 of 29 watched machines are at 0.9 or better and one conveyor is at 0.6 with an open incident
- **THEN** the card shows the conveyor with a link to its incident, and a fold with the other 28 machines

#### Scenario: All in good condition
- **WHEN** every watched machine is at 0.9 or better
- **THEN** the card says so and lists them only in the fold

### Requirement: Proposed work on the supervisor page
The supervisor page SHALL list the work that reviews propose (every record that is not a failure mode) while it waits
for a decision, with "Create the work" taking an owner and due date and "Not needed" taking a reason. The
engineer page SHALL list the follow-up work already created.

#### Scenario: Create the work
- **WHEN** an operator creates proposed work with an owner
- **THEN** it leaves the proposed list and appears in the follow-up work of the engineer page with that owner

#### Scenario: Not needed
- **WHEN** an operator marks proposed work as not needed with a reason
- **THEN** it leaves the proposed list and the reason is kept

### Requirement: Fire alarm stops on the supervisor page
The supervisor page SHALL show the areas where a fire alarm stops ACO's actions, each with the open incidents that its
alarm panels raised, and list areas without an alarm in a fold. While an alarm stops ACO, the card SHALL be the first of
the page; without fire alarm panels in the run it SHALL be left out.

#### Scenario: Alarm in an area
- **WHEN** a fire alarm panel reports an alarm
- **THEN** the card shows the area with the incident of the alarm, and the overview banner links to that incident

#### Scenario: No alarm
- **WHEN** no area has an alarm or waits for an admin
- **THEN** the card says that ACO may act in every area and lists the watched areas in a fold
