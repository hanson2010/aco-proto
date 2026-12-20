# video-wall Specification

## Purpose

TBD - created by archiving change add-video-wall. Update Purpose after archive.

## Requirements

### Requirement: Wall page
The system SHALL offer a page for a video wall that fills the browser window without menu and without scrolling, whose
sizes follow the height of the window, and that needs nobody to use it. Lists SHALL show what fits and count the rest.
When ACO was started again the page SHALL load itself again.

#### Scenario: Window of a wall
- **WHEN** the page is shown full screen in a window of 3840 by 1080 pixels
- **THEN** all its parts are visible at once, nothing scrolls, and the text is larger than on a window half as high

### Requirement: Language and run of the wall
An address that names a language SHALL show the wall in that language without changing the language that the reader
chose. The wall SHALL show the run chosen in the other pages of the same browser, and say when it is an older run.

#### Scenario: Wall in a language of its own
- **WHEN** a browser that shows the pages in English opens #/wall/zh-CN
- **THEN** the wall is in Chinese, and the other pages stay in English

#### Scenario: Older run chosen elsewhere
- **WHEN** a person chooses to see run 10 on the simulation page while the wall is open in another window of the browser
- **THEN** the wall shows run 10 at once and its top line says it is an older run

### Requirement: Freshness
The top line SHALL show, centred, the airport time, the run, and whether ACO may act or only advises. After 10 seconds without an answer from ACO it SHALL show
how long there has been no data, in amber, and after 30 seconds in red.

#### Scenario: ACO stops answering
- **WHEN** the page has had no answer for 40 seconds
- **THEN** the age is shown in red and larger, so that nobody takes the picture for the present

### Requirement: Broken and where
The left column SHALL count failing and at-risk IT and MEC equipment and the equipment that stopped sending data in the
run, list power supplies near their limit, and list the
open incidents by priority with cause, owner, age, the services and number of flights each one hurts, and the equipment
it puts at risk: by name up to three, else by type. The plan SHALL show
the state of the equipment and mark each open incident with its number where its cause is.

#### Scenario: Incident on a database
- **WHEN** incident 7 has priority P1 and its cause is the database fids-01
- **THEN** the left column lists #7 first, and the plan marks #7 where fids-01 is, or on the place that contains it

#### Scenario: What is at risk
- **WHEN** the north fence controller stopped sending and its three fence sections are at risk
- **THEN** the left column counts 3 at risk, and its incident lists them under "Equipment at risk"

### Requirement: Parts of a line
On the wall, the parts of a line that are not sentences SHALL be set apart by a middle dot, not by a full stop.

#### Scenario: Work order
- **WHEN** work order 8 on the flight information core is due at 14:32
- **THEN** the wall shows "Flight information core work order 8 · due 14:32"

### Requirement: Passengers ahead
In the room that the plan leaves below it, the wall SHALL show the passengers who depart and who arrive in each quarter
hour of the next three hours, by the expected times of their flights, and name the quarter hour with the most.

#### Scenario: Peak ahead
- **WHEN** 1,406 passengers depart or arrive between 15:15 and 15:30, more than in any other quarter hour
- **THEN** the column of 15:15 is the highest and the wall names 1,406 at 15:15

### Requirement: Consequences
The right column SHALL answer three questions, each in its own card and each fact once: which services suffer, with
their downtime this month against what their target allows and the incidents behind them; which flights are hit, with
the counts of affected and at-risk flights and the next flights at risk with time, gate, step and incident; and where
passengers are squeezed, with the most crowded areas against their limit and the queue time.

#### Scenario: Order of services
- **WHEN** perimeter protection is at risk and the other services are normal
- **THEN** perimeter protection comes first, then the others as the business view orders them: by state, then criticality

#### Scenario: Flight hit by an incident
- **WHEN** flight MU5301 at gate E12 is at risk from incident 7
- **THEN** it is listed only in the card of flights, with #7, and #7 is the incident listed on the left

### Requirement: Decisions and work
Below the incidents the wall SHALL list the actions that wait for a decision, and the work on site: open work orders,
overdue ones marked, and maintenance going on now. A list without entries SHALL not be shown.

#### Scenario: Action waits for approval
- **WHEN** action 3 of incident 7 waits for approval
- **THEN** the wall lists it under the waiting decisions with #7 and its name

### Requirement: Next day
The left column SHALL list what the next 24 hours bring for the technical team: maintenance that begins, inspections due,
and worn machines with a condition below 0.9 or an estimated end of life. Without them it SHALL say that nothing is
planned. Without open incidents it SHALL say so and name the last incident closed in the run.

#### Scenario: Calm night
- **WHEN** no incident is open, incident 4 was closed 3 hours ago, and an inspection is due at 06:00
- **THEN** the left column says that nothing is broken, that #4 was closed 3 h ago, and lists the inspection at 06:00

### Requirement: Quiet airport
The wall SHALL also show what is normal: every airport service with its downtime this month against what its target
allows, the departures, arrivals and delayed flights of the next hour, and the passengers expected in the next hour.

#### Scenario: No incident
- **WHEN** no incident is open
- **THEN** the services, the traffic and the passengers of the next hour are still shown

### Requirement: Latest changes
The bottom line SHALL show the last 10 changes of the run, newest first, as a slow marquee: incidents opened, taken,
raised, escalated or closed, actions, fire alarms, maintenance and flight changes, each with its time and incident.
A change of the last minute SHALL be highlighted. The line SHALL stand still when everything fits, and when the computer
asks for less motion.

#### Scenario: New incident
- **WHEN** incident 9 is opened
- **THEN** "#9 opened" comes first in the line, highlighted for a minute

### Requirement: Named flights and downtime
The wall SHALL name the delayed flights of the next hour when there are three or fewer, and say of a service without a
downtime figure whether it has no target or was not measured in the run.

#### Scenario: One delayed flight
- **WHEN** one flight of the next hour, SMP1052, is delayed
- **THEN** the flights card says "1 delayed: SMP1052"
