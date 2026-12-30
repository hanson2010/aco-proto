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

### Requirement: What ACO did
Both views of the overview SHALL list every action of the run, the latest first, with the time it last moved, its state, who
approved it, its incident if it has one, and the energy saved if this can be claimed. More than five SHALL be folded.

#### Scenario: Cooling setting without an incident
- **WHEN** an approved change of the chilled water has been checked
- **THEN** the overview lists it with the approver and the estimated saving, although there is no incident

### Requirement: Incident from start to finish
The system SHALL show for each incident the events, alerts, causes, decisions, actions, checks,
review and follow-up in time order.

#### Scenario: Step without a record
- **WHEN** a step of the loop has not taken place
- **THEN** it is shown as missing and not left out

### Requirement: Pages for the supervisor and the engineer
The web interface SHALL have a page for the supervisor of a shift, with the causes to confirm or to have checked, the actions
to approve, the other proposals, the open work of the engineers, the open incidents, maintenance windows and
fire alarm stops, and a page for the engineers on site, with the work orders, checks of a cause first, inspections,
follow-up work and the condition of equipment. The technical view of the overview SHALL show the load against limits,
cooling and the data sources. There SHALL be no separate pages for incidents and maintenance; their earlier addresses SHALL lead to the
supervisor and the engineer. The rights of a person SHALL be the same on every page. An engineer
SHALL begin with the engineer page, a supervisor with the supervisor page, and everybody else with the overview.

#### Scenario: Runbook drafted by the LLM
- **WHEN** the LLM has drafted a runbook and nobody has decided about it
- **THEN** the reviews page shows its steps and its incident before the other runbooks, and a supervisor can accept or decline it there

#### Scenario: Result entered while the run is paused
- **WHEN** a run paused for the cause of an incident, and the result of the check is entered while nothing else waits
- **THEN** the run goes on

#### Scenario: Paused without anything to decide
- **WHEN** a run is paused and nothing waits for a decision any more
- **THEN** every page says what the run had paused for, or that somebody stopped it or ACO was restarted

#### Scenario: Engineer sent from the supervisor page
- **WHEN** a supervisor sends an engineer to check a cause while the run waits and nothing else waits for people
- **THEN** the run goes on, and the engineer page shows the work order

#### Scenario: Run waits for a result
- **WHEN** the time for a check is over
- **THEN** every page says so and leads to the engineer page, where the result can be entered

### Requirement: Failure path diagram
The system SHALL show the resources of an incident as a diagram with the suspected cause, the
affected resources and the direction in which the failure spread. Every affected airport service SHALL be in the diagram
or named below it. One that fails or did not work for a while SHALL have a box of its own with its downtime; several that are
only at risk can share a box, which lists them on a click. The flights and passengers behind the services SHALL stand below the diagram. The incident page
SHALL NOT list the services a second time.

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
- **WHEN** a duty manager exports a review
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

### Requirement: Data sources on the overview
The technical view of the overview SHALL say in one line how many data sources were read in the run shown and whether all
answer, and name the controllers that stopped answering and those with values in alarm, each a link to its side panel. The
line SHALL open, in the side panel, the measuring-point files that were read in the run, by protocol, each with its
controller, address and number of points, and SHALL count the files that were not read. For each listed file it SHALL show
the last exchange: the question and the answer as bytes or text, and each reading with its address, raw value, scale, value
and quality. The mark of the line SHALL lead to the help topic about data sources.

#### Scenario: After a run through measuring points
- **WHEN** a person opens Data sources in the technical view during or after a run of `protocols-quiet`
- **THEN** each of the eleven protocols shows its files that were read, each with the bytes of its last exchange and the
  readings made of them, and the panel says how many of the loaded files were not read

#### Scenario: Run that reads directly
- **WHEN** the run shown handed its data to ACO directly
- **THEN** the line says that data sources are not used in this run

### Requirement: Data source of a resource
The side panel of a resource that was read over a protocol in the run shown SHALL say through which protocol, controller and
address, when it was last read, and whether the controller stopped answering, and SHALL open the last question and answer
with only the readings of this resource. The side panel of a controller SHALL show the readings of all resources it answers
for, each a link to its resource. A resource that was not read over a protocol in the run SHALL have no such part.

#### Scenario: Conveyor behind a controller
- **WHEN** a person opens conveyor CV-T3-009 in a run of `protocols-quiet`
- **THEN** the panel says that it was read through Baggage controller 2 over OPC UA, with a link to that controller

### Requirement: Who speaks for whom
The list of data sources SHALL have a view, by the loaded measuring points, of the IT components and MEC equipment that answer for others, with those others; those that another one answers for; those that answer only for themselves; and those
that no measuring point covers, apart by whether metrics are defined for their type. Each SHALL be a link to its side panel.

#### Scenario: Baggage controller
- **WHEN** a person opens the view with the sample airport
- **THEN** Baggage controller 1 stands among those that speak for others, with its four conveyors and its sorter

### Requirement: Resources without a data source
The technical view of the overview SHALL count the IT components and MEC equipment that no measuring point covers and that
have no other state in the run in a fold of their lane, and SHALL show all others by type, with "No data in this run" for
those that a measuring point covers but that have no state.

#### Scenario: Affected without a data source
- **WHEN** a failure affects a virtual machine, which no measuring point covers
- **THEN** it stands with the others and not in the fold

### Requirement: Older run marked at the clock
While the pages show an older run, the line under the clock SHALL say so with its number, and lead back to the latest run,
on every page but the help and the settings. The strip above the pages SHALL only tell what goes on or waits for people.

#### Scenario: Forgotten choice
- **WHEN** a person chose run 2 of 6, and opens ACO again in the same browser the next day
- **THEN** the pages show run 2, marked as an older run under the clock, and one click shows run 6

### Requirement: One style for tips and links to help
The web pages SHALL mark everything that explains itself in one way: text that only has a tip has a dotted underline and
the help cursor and shows its tip with the keyboard focus too, bars and drawings with a tip have the help cursor, and what
can be clicked has the hand. What leads to the help page SHALL carry the ⓘ mark, in one colour; no other link has it.
Every level P0 to P3 and tier T1 to T3 in what ACO writes SHALL have a tip with its meaning; the coloured badge of a priority
keeps its look.

#### Scenario: Type of a resource
- **WHEN** a person opens a resource in the side panel
- **THEN** its type has the same mark as the titles of the cards, and a click opens the type on the help page

### Requirement: Tips in the data sources
In the data sources, protocols, files, the question, the answer, their bytes and the columns of the readings SHALL
explain themselves when the pointer rests on them, in the chosen language.

#### Scenario: Scale
- **WHEN** a person rests the pointer on the column "Scale"
- **THEN** a tip says that the raw value times the scale is the stored value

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

### Requirement: Relations in the side panel
The side panel of a resource SHALL show its attributes, and its relations as a diagram: above the resource what relies on
it, below it what it relies on, its location included, each group with the name of the relation as read from the
resource, and apart from them the relations along which no failure spreads. At the top it SHALL show what a failure of the resource
reaches only through others, airport services by name and the rest by type, each with the resources between.

In the side panel every arrow SHALL lead from the resource to the others, the way the relation is read, and none SHALL stand
for a failure; the state of each resource shows trouble. In the failure path diagram of an incident every arrow SHALL point
the way the failure spreads.

#### Scenario: Door that serves staff access
- **WHEN** a person opens a staff door
- **THEN** staff access stands above it, and the relation reads "serves"

#### Scenario: Conveyor that affects more than its neighbours
- **WHEN** a person opens a conveyor that feeds a sorter
- **THEN** the sorting exits behind the sorter stand at the top as one group, and each says that it is affected through the sorter

### Requirement: Finding the way in the side panel
The side panel SHALL lead back and forward through what it showed since it was opened: resources, lists of resources and
texts such as the history. Each button SHALL name where it leads, and a place gone back to SHALL be scrolled to where it was
left. Closing the panel SHALL forget the way. Each page SHALL keep its own panel while the browser shows
other pages: on the way back it is open again with what it showed, read anew, scrolled to where it was left and with its
way back and forward. Another person or language, or loading the page anew, SHALL forget the panels of the other pages. The
name of what is shown, these buttons and the
close button SHALL stay in sight while the panel scrolls, with links to its parts where it has several: condition,
readings and relations.

#### Scenario: Back from a neighbour
- **WHEN** a person opens a conveyor, follows a relation to its sorter and goes back
- **THEN** the panel shows the conveyor again, scrolled to where it was, and offers the way forward to the sorter

#### Scenario: Another page and back
- **WHEN** a person opens a chiller on Overview, looks at Engineer and returns to Overview
- **THEN** the panel is closed on Engineer, and on Overview shows the chiller again

### Requirement: Condition in the side panel
The side panel of a machine whose wear is watched in the run shown SHALL show its condition: the value, each measure
with its share, value, normal value and limit or why it is unknown, the time until the limit or why none is given, the
advice while it declines, and its replaced parts.

#### Scenario: Conveyor clicked in the list of equipment
- **WHEN** a person clicks a conveyor in "IT components and MEC equipment"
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

### Requirement: Business view of the overview
The business view of the overview SHALL show the airport services, then the plan colored by services, then the chart
"Gates and passengers": the flights at each gate and below them, on the same time, a bar of the passengers departing
and arriving in each quarter hour, with their figures and the total. The services without readings in the run SHALL always be shown, after the others, under a line that counts them.

#### Scenario: Services without readings
- **WHEN** 3 airport services have no readings in the run
- **THEN** the business view shows "3 services without readings in this run" with the 3 services below it, unfolded

#### Scenario: Passengers below the gate chart
- **WHEN** the gate chart shows six hours
- **THEN** below the gates there are 24 bars, one for each quarter hour, stacking departing and arriving passengers, each with its figure and the total above the bar

### Requirement: Plan colored by services
On the plan of the business view, equipment SHALL show the state of the services it serves only where a service in trouble
is hurt through it; the rest of what serves that service SHALL show normal.

#### Scenario: One side of the fence
- **WHEN** perimeter protection is at risk because the north fence controller stopped sending
- **THEN** the business view shows the north fence sections at risk and the other sections normal

### Requirement: Plan without technical devices
The plan of the business view SHALL keep the drawing of the technical view, and show places, aircraft and what passengers and bags
use. It SHALL show another device only when an airport service is hurt through it. Rooms with only technical devices SHALL NOT open
a plan.

#### Scenario: Quiet pier
- **WHEN** no service is in trouble and a person opens the east pier in the business view
- **THEN** its gates, boarding bridges and flight displays are shown, and no wireless access points, cameras or controllers

#### Scenario: Server room
- **WHEN** a person clicks server room A in the business view
- **THEN** the side panel of the room opens and not its plan

### Requirement: Explained services and incidents
In the business view each incident SHALL name its cause, and each service SHALL name the incidents that put it at risk or
make it fail, with their causes in its tip. A service without readings in the run SHALL say that it is not measured,
not show its whole allowance as left.

#### Scenario: Service at risk
- **WHEN** incident 11, caused by the east pier distribution switch, puts the east pier flight displays at risk
- **THEN** the incident says "Cause: Distribution switch east pier" and the service says "Incident 11"

### Requirement: Proposals on the supervisor page
The supervisor page SHALL list in one card the follow-up work from any run that waits for approval, proposed by a review or by
the LLM, with the number that wait and one line for each. Work of the LLM SHALL have its mark and the same decision:
"Create the follow-up work" with an owner, chosen from the engineers (or, without any, from everybody who may do their work), and a due date, or "Not needed" with a
reason. The card SHALL stand below the causes and actions. The engineer page SHALL list the follow-up work already created.
The supervisor page SHALL show open incidents only. The reviews page SHALL list all closed incidents, the latest first, with those of the run shown marked, each leading to its review,
and the drafted runbooks to accept or decline; a reference case SHALL be decided, and the reports of the LLM on an incident SHALL stand, on the page of its review.

#### Scenario: Work proposed by the LLM
- **WHEN** the LLM has proposed follow-up work from several closed incidents
- **THEN** it stands beside the work that reviews propose, and creating it with an owner makes it follow-up work of the engineer page

#### Scenario: Create the work
- **WHEN** a supervisor creates proposed follow-up work with an owner
- **THEN** it leaves the proposed list and appears in the follow-up work of the engineer page with that owner

#### Scenario: Not needed
- **WHEN** a supervisor marks proposed follow-up work as not needed with a reason
- **THEN** it leaves the proposed list and the reason is kept

### Requirement: Fire alarm stops on the supervisor page
The supervisor page SHALL show the areas where a fire alarm stops ACO's actions, each with the open incidents that its
alarm panels raised, and list areas without an alarm in a fold. While an alarm stops ACO, the card SHALL be the first of
the page; without fire alarm panels in the run it SHALL be left out.

#### Scenario: Alarm in an area
- **WHEN** a fire alarm panel reports an alarm
- **THEN** the card shows the area with the incident of the alarm, and the overview banner links to that incident

#### Scenario: No alarm
- **WHEN** no area has an alarm or waits for a supervisor
- **THEN** the card says that ACO may act in every area and lists the watched areas in a fold

### Requirement: Lines that open a page
A line in a list that opens the page of an incident or a review SHALL end with › and be highlighted on pointing. The line
of an open incident SHALL say what waits inside it: actions to decide, the cause to confirm, open work orders, or that it
is ready to close.

#### Scenario: Action waits
- **WHEN** an open incident has an action that waits for a decision and an unconfirmed cause
- **THEN** its line says that one action waits for a decision and that the cause is to be confirmed

#### Scenario: Ready to close
- **WHEN** an open incident has no waiting action, no open work order and no active alert
- **THEN** its line says that it is ready to close

#### Scenario: One open incident
- **WHEN** exactly one incident is open
- **THEN** the list says that its page shows how the failure spreads, the evidence, the possible causes and what to decide

### Requirement: Title line of cards
Every card of a decision, an action and a work order SHALL begin with a title line that names it by its number, with a link to its
incident where the card stands outside the page of the incident. An incident in a list SHALL have its number at the
beginning of its title.

#### Scenario: Work order of an incident
- **WHEN** an engineer opens the Engineer page
- **THEN** each card has a title such as "Work order 4" and a link to its incident in the same line

### Requirement: Summary of what ACO brought
The Reviews page SHALL show, beside the reviews, what ACO brought in the run that the pages show, once it has finished: how long
the same fault lasted when ACO acted and when no action was carried out, the measured energy of cooling and the comfort on the
same day with and without a change by ACO, how long before a safety limit was exceeded ACO had warned, and the figures of this run. It SHALL
name the run that it is compared with, of the same scenario and seed in the other mode. Without one, ACO SHALL calculate the same run without
actions in the background, on a copy of the database and without adding a run, say so meanwhile, store the result, and
show the figures of both side by side.
The statistics over all runs SHALL stand below, with the goals at once and, when a person opens it, the same over all finished
runs, with those in which ACO acted beside those in which it only advised. The pages SHALL
NOT compare two chosen runs; the command line does.

#### Scenario: Older run chosen
- **WHEN** a person chooses an older run
- **THEN** the first card is about this run, and the statistics over all runs stay the same

#### Scenario: Same scenario in both modes
- **WHEN** a scenario was run with an action carried out, and again with the same seed while ACO only advised
- **THEN** the summary says how long the fault lasted each time and how much shorter it was

#### Scenario: Day without a fault
- **WHEN** ACO changed the chilled water temperature in a run, and the same scenario and seed was run without a change
- **THEN** the summary says how much energy cooling used each time, and which share of the readings was in the comfort range

#### Scenario: Equipment that only people may act on
- **WHEN** a value such as the temperature of a UPS battery exceeds its safety limit after ACO opened the incident
- **THEN** the summary says how long before the limit ACO warned, and claims no shorter fault

#### Scenario: Only one mode so far
- **WHEN** ACO acted in a run, no run in the other mode exists, and a person opens the Reviews page
- **THEN** ACO calculates the same run without actions, and the summary then shows the comparison

#### Scenario: Different scenarios
- **WHEN** the runs of the two modes cover different scenarios
- **THEN** the summary says that only the sentence about the same faults compares like with like

### Requirement: Runbooks
The Reviews page SHALL list all runbooks, each with its tier, what it is for, its steps, its check and its undo steps, and
who accepted it if it came from a draft; only a supervisor can remove such a runbook, and none of the catalogue.

#### Scenario: Accepted runbook
- **WHEN** a supervisor has accepted a drafted runbook
- **THEN** the page lists it with its steps and who accepted it, and a supervisor can remove it there

### Requirement: What the LLM contributes
Everything that comes from the LLM SHALL have the same mark and stand where it is needed: its cause and suggestion near the top of
the page of the incident, its cause beside the decision of the supervisor, what ACO asked by itself in what ACO did, and
its follow-up work on the supervisor page, and its runbooks and reports on the reviews page. While ACO asks, every page SHALL say so.

#### Scenario: Cause to confirm
- **WHEN** the LLM named a cause for an incident whose cause waits for confirmation
- **THEN** the supervisor sees whether it is the calculated cause or another one
