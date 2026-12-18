# operator-views Specification

## Purpose

Shows people what they need at a glance, and makes the whole path of an incident visible and easy
to pass on.

## Requirements

### Requirement: One overview for both domains
The system SHALL show the state of airport services, IT systems and equipment in one view, with open
incidents ordered by priority.

#### Scenario: Unknown state
- **WHEN** a resource sends no data
- **THEN** it is shown as unknown and clearly differs from a healthy one

#### Scenario: Business view
- **WHEN** an admin opens the overview in the business view
- **THEN** airport services, affected flights and decisions waiting for approval come first

### Requirement: Incident from start to finish
The system SHALL show for each incident the events, alerts, causes, decisions, actions, checks,
review and lessons in time order.

#### Scenario: Step without a record
- **WHEN** a step of the loop has not taken place
- **THEN** it is shown as missing and not left out

### Requirement: Failure path diagram
The system SHALL show the resources of an incident as a diagram with the suspected cause, the
affected resources and the direction in which the failure spread.

#### Scenario: Voltage dip
- **WHEN** the incident of the voltage dip is opened
- **THEN** the diagram leads from the power supply to baggage handling, cooling and the server room

### Requirement: Readable export
The system SHALL export each review and report as one document that can be read without ACO, with
its sources, the time of export and the statement that the data is simulated.

#### Scenario: Unconfirmed content
- **WHEN** an exported review contains an unconfirmed cause or a draft
- **THEN** the document marks it as such

#### Scenario: Export by role
- **WHEN** a viewer exports a review
- **THEN** it contains only what this role may see

### Requirement: Original records unchanged
The system SHALL show logs, imported documents and texts entered by people in their original
language, and mark a translation as such when one is added.

#### Scenario: Chinese log entry
- **WHEN** an English reader opens evidence that is a Chinese log entry
- **THEN** the original entry is shown, and any translation is marked and shown next to it

### Requirement: Language change in a view
The system SHALL keep the open incident and all entered data when a person changes the language.

#### Scenario: Change while an incident is open
- **WHEN** a person changes from English to Chinese while writing a closing note
- **THEN** the same incident is shown in Chinese and the note is kept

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
