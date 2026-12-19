## ADDED Requirements

### Requirement: Compact condition card
The condition card of the maintenance page SHALL list, worst first and one line each, the watched machines whose
condition is below 0.9, or unknown for a reason other than standing still, that have an estimated time until their limit, or that have an open incident, each
with its open incidents. It SHALL count the other watched machines in a fold that lists them in the same form.

#### Scenario: Most machines in good condition
- **WHEN** 27 of 29 watched machines are at 0.9 or better and one conveyor is at 0.6 with an open incident
- **THEN** the card shows the conveyor with a link to its incident, and a fold with the other 28 machines

#### Scenario: All in good condition
- **WHEN** every watched machine is at 0.9 or better
- **THEN** the card says so and lists them only in the fold

### Requirement: Condition in the side panel
The side panel of a machine whose wear is watched in the run shown SHALL show its condition: the value, each measure
with its share, value, normal value and limit or why it is unknown, the time until the limit or why none is given, the
advice while it declines, and its replaced parts.

#### Scenario: Conveyor clicked in the list of equipment
- **WHEN** a person clicks a conveyor in "IT components, MEC equipment and places"
- **THEN** the side panel shows its condition with the measures that lowered it

#### Scenario: Standby conveyor
- **WHEN** a standby conveyor stood still during the last day and has no open incident
- **THEN** it is listed in the fold with its reason, not among the machines that need a look

### Requirement: Tips on readings
Every chart of a metric SHALL explain itself when the pointer rests on its title: the latest value and its time, how
often the metric is read, which side is worse, its limit, the shaded usual range and a change of a setting when they are
drawn, and whether its wear is watched. Condition values and the bars of load against limits SHALL explain their scale
in the same way.

#### Scenario: Belt speed in the side panel
- **WHEN** a person rests the pointer on the title "belt speed" of a conveyor
- **THEN** a tip says how often it is read, that lower is worse, and that below its limit of 1.6 m/s an alert starts
