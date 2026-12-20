## ADDED Requirements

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
