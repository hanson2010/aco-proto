# cooling-advice Specification

## Purpose

Proposes cooling settings that save energy while keeping passengers comfortable, and shows when a
chiller is wasting energy because it is wearing out.

## Requirements

### Requirement: Regular proposals
The system SHALL propose cooling settings at a configured interval of 30 to 60 minutes when a
change is expected to save energy or restore comfort.

#### Scenario: Fewer passengers expected
- **WHEN** the forecast shows few passengers for the next hour
- **THEN** a proposal shows the present and new settings, the expected energy saving and the expected temperature in each area

#### Scenario: No useful change
- **WHEN** no change is expected to bring an improvement
- **THEN** no proposal is made

### Requirement: Approval of every change
The system SHALL treat each change of cooling settings as a T2 action that a supervisor
approves, and withdraw a proposal when the next one is due.

#### Scenario: Nobody approves
- **WHEN** a proposal is not approved before the next one is due
- **THEN** it expires and the settings stay as they are

### Requirement: Fast control stays with the equipment
The system SHALL NOT respond to changes that need a reaction within minutes; the equipment's own
controllers handle them with or without ACO.

#### Scenario: Doors open on a hot day
- **WHEN** the temperature rises within a few minutes
- **THEN** the simulated controllers respond, and ACO shows the event without changing a setting

### Requirement: Comfort before energy
The system SHALL NOT propose settings that are expected to take temperature, humidity or CO₂ of an
occupied area out of its configured range.

#### Scenario: Saving against comfort
- **WHEN** the setting with the lowest energy use would make the east pier too warm
- **THEN** it is not proposed

#### Scenario: Comfort suffers after a change
- **WHEN** an occupied area leaves its range during the check after an approved change
- **THEN** the earlier settings are restored and the incident or proposal shows why

### Requirement: Limits of settings
The system SHALL refuse every setting outside the range that the equipment's description allows.

#### Scenario: Water too cold
- **WHEN** a proposed chilled water temperature is below the lowest allowed value
- **THEN** it is refused before anyone is asked to approve it

### Requirement: Energy result
The system SHALL compare the energy used after a change with the energy expected without it, and
show the result together with the share of time in the comfort range.

#### Scenario: Result shown
- **WHEN** an approved change has been in effect for one interval
- **THEN** the saving is shown as an estimate next to the comfort result

### Requirement: Chiller losing efficiency
The system SHALL provide a scenario in which a chiller slowly uses more energy for the same cooling
while the terminal is busy and the weather is hot.

#### Scenario: Wear told apart from demand
- **WHEN** the scenario is run
- **THEN** an incident names the chiller's falling efficiency and shows that passengers and weather explain only part of the rise in energy use

#### Scenario: Hot and busy day without a fault
- **WHEN** the same day is run with a healthy chiller
- **THEN** no incident about the chiller is created
