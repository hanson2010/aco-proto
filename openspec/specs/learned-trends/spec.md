# learned-trends Specification

## Purpose

Learns from simulated outcomes to notice worsening equipment and to judge when it is best to step
in, and proves its value against simple trend rules before anyone relies on it.

## Requirements

### Requirement: Learned detection of worsening
The system SHALL use a learned method, next to the trend rules, to decide from the readings so far
whether equipment is getting worse.

#### Scenario: Found before the rules
- **WHEN** the learned method finds a worsening bearing and the trend rules do not yet
- **THEN** a warning is shown, marked as learned, with the metrics it is based on

#### Scenario: Both find it
- **WHEN** the learned method and the trend rules report the same resource
- **THEN** one incident is created that names both

#### Scenario: Only the learned method warns
- **WHEN** a warning comes from the learned method alone
- **THEN** it can lead to an inspection, and a switch or repair is proposed only after a person has confirmed the warning

### Requirement: Advice on when to step in
The system SHALL advise for worsening equipment whether to keep watching, inspect or repair, and by
when, considering the trend, the flight load and the cost of acting too early or too late.

#### Scenario: Worn conveyor bearing
- **WHEN** a bearing is wearing and a quiet period comes before the earliest expected failure
- **THEN** a repair in that quiet period is advised, with the expected effect of acting now and of waiting

### Requirement: Proven before use
The system SHALL compare learned advice with the trend rules on simulated runs that were not used
for learning. It SHALL be used only if it misses no more failures, gives no more false warnings, and
finds worsening earlier or has a lower total cost.

#### Scenario: Not better
- **WHEN** the learned advice misses more failures than the trend rules
- **THEN** it is not used, and the comparison shows why

#### Scenario: Better
- **WHEN** it passes the comparison
- **THEN** an admin can put this version into use, and the decision is recorded

#### Scenario: Earlier but less reliable
- **WHEN** the learned method finds worsening earlier but gives more false warnings than the trend rules
- **THEN** it is not used

### Requirement: Warnings cannot be hidden
The system SHALL show every warning of the trend rules, whatever the learned advice says.

#### Scenario: Different opinions
- **WHEN** the trend rules warn and the learned advice is to keep watching
- **THEN** the warning and both opinions are shown

### Requirement: Unknown conditions
The system SHALL give no learned advice for equipment or conditions that differ from those it
learned from, and state the reason.

#### Scenario: New conveyor model
- **WHEN** a conveyor model is added that was not part of the learning runs
- **THEN** only the trend rules are used for it

### Requirement: No learning during operation
The system SHALL keep a version unchanged while it is in use; learning creates a new version that
must be proven again.

#### Scenario: Repeatable advice
- **WHEN** the same version is given the same data twice
- **THEN** the advice is the same

### Requirement: Simulated origin shown
The system SHALL state with all learned advice that it was learned from simulated equipment.

#### Scenario: Advice opened
- **WHEN** a user opens learned advice
- **THEN** its version, the number of learning runs and this statement are shown
