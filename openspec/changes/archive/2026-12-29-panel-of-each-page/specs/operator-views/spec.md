## MODIFIED Requirements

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
