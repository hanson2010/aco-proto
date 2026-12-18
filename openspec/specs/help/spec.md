# help Specification

## Purpose

Explains the pages where people look at them, and the ideas behind them on one help page.

## Requirements

### Requirement: Explanation at each place
The system SHALL show a mark beside every card title and the main controls of the pages. Pointing at the mark or
moving the keyboard focus to it SHALL show a short explanation in the chosen language, and clicking it SHALL open the
help topic that it belongs to.

#### Scenario: Possible causes
- **WHEN** a person points at the mark beside "Possible causes"
- **THEN** a short explanation of the ranking appears, and a click opens the topic about incidents and causes

### Requirement: Help page
The system SHALL offer a help page in the menu, also before the first run, with getting started, the concepts of ACO
and a glossary of the terms on the pages, in each offered language.

#### Scenario: Glossary in Chinese
- **WHEN** a person who reads Chinese opens the glossary
- **THEN** every term and its explanation are in Chinese

### Requirement: Model of the airport
The help page SHALL explain the model of the airport, as an ontology of resources, relations, events, actions and
decisions, and SHALL show from the loaded airport its types of resources, its types of relations with the names of both
sides and the side that a failure reaches, its runbooks with their tiers, and the decisions of people with the least role
for each. Each page SHALL say beside its title which parts of the model it shows.

#### Scenario: A new type in the catalogue
- **WHEN** a type of resource is added to the catalogue and loaded
- **THEN** the help page lists it under its domain with the number of its resources, without a change of the help texts

### Requirement: Complete help texts
Every mark SHALL have an explanation and a topic in each offered language, and every explanation SHALL belong to a mark
or a topic.

#### Scenario: New card without help
- **WHEN** a mark names an explanation that a language lacks
- **THEN** the tests fail

### Requirement: Data sources
The help page SHALL explain, in text that does not change with runs, how a reading travels from a controller to ACO, and
each protocol that ACO reads: what speaks it, how a question and its answer look, and how a measuring point is addressed.

#### Scenario: Before any run
- **WHEN** a person opens the topic before the first run
- **THEN** it explains the eleven protocols, each with an example of an address
