# airport-plans Specification

## Purpose

Shows where things are: plans of the airport on the overview, coloured by state.

## Requirements

### Requirement: Plans on the overview
The system SHALL show a plan on the overview in which each shape stands for a resource and shows its state. A place SHALL
show the worst state of everything in it.

#### Scenario: Failure in a pier
- **WHEN** a display at gate E03 is abnormal
- **THEN** the east pier is abnormal on the site plan, and its plan shows gate E03 and the display as abnormal

### Requirement: Moving between plans
A person SHALL be able to open the plan of a place from the plan above it, go up one level and go back to the site plan
with a button each. A small site plan SHALL stay beside every plan, framing the part that the plan shown enlarges, and
SHALL open a place when it is clicked.

#### Scenario: From the site plan to a pier and back
- **WHEN** a person opens the east pier from the site plan and then clicks the west pier on the small site plan
- **THEN** the plan of the west pier is shown, the small site plan frames it, and one button leads back to the site plan

### Requirement: Labels on plans
Unnamed equipment SHALL show its short tag where it fits, and scenery MAY carry a caption in each language.

#### Scenario: Equipment without a name
- **WHEN** a plan shows a device that has no name of its own
- **THEN** its short tag is written on it where there is room, and its full name is given when it is pointed at

### Requirement: Every place and device drawn
The sample plans SHALL draw every place and every physical device of the sample airport, and every plan SHALL be reached
from the site plan. Virtual machines, applications, databases and similar resources are not drawn.

#### Scenario: Sample airport
- **WHEN** the plans are read with the sample airport loaded
- **THEN** no place or device is missing, and every plan can be opened from the site plan

### Requirement: Plans that look like the airport
A shape MAY name how it looks (look), an icon beside its name (icon), a turn in degrees (turn), a size (size, of a dot)
and a short painted text (mark). Shapes without a resource SHALL be drawn as scenery, such as grass, aprons, parked aircraft,
trees and seats, and SHALL not respond to the pointer. A resource SHALL look like its type unless its shape names a
look, and its state SHALL stay visible over the look in both themes.

#### Scenario: Site plan
- **WHEN** the site plan is shown
- **THEN** the runway has its markings and numbers, aircraft stand at the piers, and the halls and rooms show their state

#### Scenario: Wrong look
- **WHEN** a shape has a look that is not text, or a mark longer than 24 characters
- **THEN** the plans file is refused

### Requirement: Wrong or partial plans
The system SHALL refuse a plans file that is not valid, naming the plan. It SHALL leave out shapes of resources that are not
loaded and plans of places that are not loaded. Without a plans file the overview shows no plan.

#### Scenario: Shape with a wrong box
- **WHEN** a box has three numbers
- **THEN** the overview names the file and the plan, and shows nothing of the plans

### Requirement: Places drawn with their contents
A place whose contents are all drawn on the same plan SHALL show its own state there and leave the states of its contents
to them. The airport plan SHALL draw the fence sections and fence controllers over the perimeter.

#### Scenario: One side of the fence
- **WHEN** the north fence controller stopped sending and the north fence sections are at risk
- **THEN** the airport plan shows the north side of the fence at risk and the other sides in their own states

### Requirement: Tips on aircraft
An aircraft drawn at a gate on a plan SHALL show, when pointed at, its gate and the flights of its turn there, with their
times, delays and what incidents do to them.

#### Scenario: Delayed departure
- **WHEN** the aircraft at gate E05 departs as SMP1052, 50 minutes late
- **THEN** pointing at it shows "Gate E05 · arrival SMP1051 at 13:01 · departure SMP1052 at 14:39 (50 min late)"

### Requirement: What is inside a place
The tip of a place whose state comes from what is inside it SHALL say what inside is in trouble, by type and number.

#### Scenario: East pier
- **WHEN** twelve flight displays and eight access points of the east pier depend on the cause of an incident
- **THEN** the tip of the east pier ends with "inside: Flight information display ×12, Wireless access point ×8"
