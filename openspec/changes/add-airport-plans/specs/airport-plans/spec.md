# Spec Delta

## Purpose

Shows where things are: plans of the airport on the overview, coloured by state.

## ADDED Requirements

### Requirement: Plans on the overview
The system SHALL show a plan on the overview in which each shape stands for a resource and shows its state. A place SHALL
show the worst state of everything in it. A person SHALL be able to open the plan of a place from the plan above it,
go back through the plans above, and pick any plan.

#### Scenario: Failure in a pier
- **WHEN** a display at gate E03 is abnormal
- **THEN** the east pier is abnormal on the site plan, and its plan shows gate E03 and the display as abnormal

### Requirement: Every place and device drawn
The sample plans SHALL draw every place and every physical device of the sample airport, and every plan SHALL be reached
from the site plan. Virtual machines, applications, databases and similar resources are not drawn.

#### Scenario: Sample airport
- **WHEN** the plans are read with the sample airport loaded
- **THEN** no place or device is missing, and every plan can be opened from the site plan

### Requirement: Wrong or partial plans
The system SHALL refuse a plans file that is not valid, naming the plan. It SHALL leave out shapes of resources that are not
loaded and plans of places that are not loaded. Without a plans file the overview shows no plan.

#### Scenario: Shape with a wrong box
- **WHEN** a box has three numbers
- **THEN** the overview names the file and the plan, and shows nothing of the plans
