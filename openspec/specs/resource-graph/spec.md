# resource-graph Specification

## Purpose

Describes IT systems and airport equipment in one graph, so that operators and later analysis
can see what a failure affects and what may have caused it.

## Requirements

### Requirement: Common resource description
The system SHALL give every resource a unique identifier, a type, a domain of IT, MEC or
APT (airport services and places), a criticality from P0 to P3, and a flag stating whether it is
safety-critical.

#### Scenario: Resources from both domains
- **WHEN** a catalogue containing a database and a baggage conveyor is loaded
- **THEN** both can be looked up by identifier and show the same common fields

#### Scenario: Type that is always safety-critical
- **WHEN** a boarding bridge is loaded with the statement that it is not safety-critical, but its type always is
- **THEN** loading is refused and the message names the resource

### Requirement: New types without code changes
The system SHALL accept a new resource type from a type definition file.

#### Scenario: New equipment type
- **WHEN** a type definition for an escalator and one escalator resource are added to the files and loaded
- **THEN** the escalator is available in lookups and queries

#### Scenario: Missing required field
- **WHEN** a resource lacks a field that its type definition requires
- **THEN** loading is refused and the message names the resource and the field

### Requirement: All-or-nothing loading
The system SHALL leave the stored catalogue unchanged when any part of a load is invalid.

#### Scenario: Relation to an unknown resource
- **WHEN** a catalogue contains a relation whose target does not exist
- **THEN** loading is refused, the message names the relation, and the previous catalogue remains

#### Scenario: Unknown relation type
- **WHEN** a catalogue contains a relation type that is not defined
- **THEN** loading is refused and the message names the type

#### Scenario: Repeated load
- **WHEN** the same valid catalogue is loaded twice
- **THEN** the number of resources and relations is the same as after the first load

### Requirement: Impact query
The system SHALL list every resource that the failure of a given resource can affect, each
with the path of relations that leads to it.

#### Scenario: Failure spreads to dependents
- **WHEN** the gateway depends on a service, the service depends on a database, and the impact of the database is requested
- **THEN** the service and the gateway are listed with their paths

#### Scenario: Power failure crosses domains
- **WHEN** one circuit powers a conveyor and a server room rack, and the impact of the circuit is requested
- **THEN** the conveyor and the rack are both listed

#### Scenario: Coordination link
- **WHEN** two resources are connected only by a coordination link
- **THEN** neither is listed as affected by the other

#### Scenario: Circular relations
- **WHEN** relations form a circle
- **THEN** the query ends and lists each resource once

#### Scenario: Unknown resource
- **WHEN** the impact of an identifier that does not exist is requested
- **THEN** the system reports that the resource is unknown instead of returning an empty list

### Requirement: Cause query
The system SHALL list every resource whose failure could affect a given resource, each with
the path of relations that leads from it.

#### Scenario: Possible causes of a slow gateway
- **WHEN** the gateway depends on a service, the service depends on a database, and the causes for the gateway are requested
- **THEN** the service and the database are listed with their paths

### Requirement: Defined failure direction
The system SHALL spread a failure from target to source for "runs on", "depends on" and "located
in", from source to target for "powers", "controls" and "serves", and not at all for "links to".

#### Scenario: Location fails
- **WHEN** a host is located in a server room and the impact of the server room is requested
- **THEN** the host is listed as affected

#### Scenario: One resource in a location fails
- **WHEN** two hosts are located in the same room and the impact of one host is requested
- **THEN** neither the room nor the other host is listed because of their location

### Requirement: Affected airport services
The system SHALL list the airport services that a failure can affect, such as flight displays, gates and
flights, separately from the affected technical resources.

#### Scenario: Database behind the flight displays
- **WHEN** an interface that serves the flight displays depends on a database, and the impact of the database is requested
- **THEN** the flight displays are listed as an affected airport service with its path

#### Scenario: No airport service affected
- **WHEN** no path leads from a resource to an airport service
- **THEN** the result states that no airport service is affected

### Requirement: Location, ownership and status
The system SHALL record the location, owning team and lifecycle status of every resource that
represents IT or airport equipment.

#### Scenario: Equipment without an owner
- **WHEN** a conveyor without an owning team is loaded
- **THEN** loading is refused and the message names the conveyor and the missing field

### Requirement: Finding resources
The system SHALL let the user list resources by type, domain, location, criticality or tag, alone
or combined.

#### Scenario: Combined filter
- **WHEN** the user asks for MEC resources in terminal T3 with criticality P0
- **THEN** only resources that meet all three conditions are listed

### Requirement: Uncertain entries need confirmation
The system SHALL record the origin and confidence of every resource and relation, and keep those
below the configured confidence out of impact and cause queries until a person confirms them.

#### Scenario: Uncertain relation
- **WHEN** a discovered relation has a confidence below the limit
- **THEN** it is listed as awaiting confirmation and is not used in queries

#### Scenario: Confirmed relation
- **WHEN** an admin confirms that relation
- **THEN** queries use it, and the person and time are recorded

### Requirement: Catalogue history
The system SHALL record what changed, when and from which origin each time a resource or relation
is added, changed or removed.

#### Scenario: Relation removed
- **WHEN** a load removes a relation that existed before
- **THEN** the history of both resources shows the removal with its time and origin

### Requirement: Conflicting sources
The system SHALL show when two sources describe the same resource differently, and keep
the value in use until an admin decides.

#### Scenario: Two locations
- **WHEN** an import places a conveyor in another zone than the present catalogue
- **THEN** both values and their origins are listed for a decision, and queries use the present one

### Requirement: Regular check of entries
The system SHALL list resources and relations that nobody has confirmed within a configured time.

#### Scenario: Old relation
- **WHEN** a relation was last confirmed longer ago than the configured time
- **THEN** it is listed for a check and stays in use
