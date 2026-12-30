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
The help page SHALL explain the model of the airport as an ontology of types, resources, fields and metrics, relations,
rules, actions, events and decisions, each with the word that is usual for ontologies. It SHALL show from the loaded
airport one relation both between two types and between two of their resources; each type with its fields, metrics, rules,
runbooks and resources and a diagram of its relations; its types of relations, drawn with the direction in which a failure
runs, and the types that they connect; the rules that data must fulfil, that ACO concludes from and that limit actions;
and the decisions of people with the least role for each. Each page SHALL say beside its title which parts of the model it shows.

#### Scenario: A new type in the catalogue
- **WHEN** a type of resource is added to the catalogue and loaded
- **THEN** the help page lists it under its domain with the number of its resources, without a change of the help texts

#### Scenario: Type of a resource
- **WHEN** a person clicks the type in the side panel of a conveyor
- **THEN** the help page shows the type with its fields, metrics and relations

### Requirement: Cause scoring
The help page SHALL show with incidents how the scores of causes are calculated, with the values in use: how each check gives
points, how the confidence follows from the first two scores, how earlier incidents count, a worked example, the limits for a
likely and an unknown cause, and when alerts become an incident. It SHALL say that the LLM gives no points. "Rules" SHALL
name only the rules of the model.

#### Scenario: Other values in the catalogue
- **WHEN** the points or limits in the catalogue are changed and ACO is started again
- **THEN** the page shows the new values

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
