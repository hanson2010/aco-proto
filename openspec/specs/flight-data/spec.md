# flight-data Specification

## Purpose

Gives every incident and action its airport context: which flights are affected, how busy the
airport is, and when a quieter period begins.

## Requirements

### Requirement: Simulated flight plan
The system SHALL read a simulated flight plan with the times, status, gate, baggage belt and
expected passengers of each flight, repeatable with the same seed.

#### Scenario: Delayed flight
- **WHEN** a flight in the plan is delayed by 40 minutes
- **THEN** its new time is used in all later results, and its earlier time stays in the history

### Requirement: Flight load
The system SHALL state for any time whether the flight load is low, normal or peak, based on the
flights per hour and configured limits.

#### Scenario: Morning wave
- **WHEN** the flights planned from 07:00 to 08:00 exceed the limit for a peak
- **THEN** the flight load for that hour is shown as peak

### Requirement: Quiet periods
The system SHALL find the next period in which a given resource is not needed by any flight for a
requested length of time. A gate and what is at it SHALL also not be quiet while an aircraft stands there.

#### Scenario: Time for a repair
- **WHEN** 90 minutes are requested for a baggage belt
- **THEN** the next period of at least 90 minutes without a flight on that belt is returned

#### Scenario: No quiet period
- **WHEN** no such period exists within the next 24 hours
- **THEN** this is stated, and the longest available period is shown

#### Scenario: Aircraft overnight
- **WHEN** a repair of a boarding bridge is requested while an aircraft stays at its gate overnight
- **THEN** the period found begins after that aircraft has left

### Requirement: Affected flights
The system SHALL list the flights that an incident can affect while it is open, with the expected
number of passengers, marked as an estimate.

#### Scenario: Gate equipment fails
- **WHEN** a boarding bridge is out of service and two flights are planned at its gate in the next 3 hours
- **THEN** both flights are listed with their expected passengers

### Requirement: Old or missing flight data
The system SHALL show the age of the flight data and treat the flight load as unknown when the
data is older than its configured limit.

#### Scenario: Flight data stops
- **WHEN** no flight data has arrived for longer than the limit
- **THEN** the flight load is shown as unknown, and the list of affected flights carries a warning

### Requirement: No change to flight data
The system SHALL NOT change gates, belts, times or any other flight data, and SHALL offer such
changes only as advice in the business view.

#### Scenario: Gate change needed
- **WHEN** a boarding bridge fault makes a gate unusable
- **THEN** a work order advises people to assign another gate, and the flight plan is unchanged

### Requirement: Aircraft turns
The simulated flight plan SHALL consist of aircraft that arrive, stay at one gate for the turn time of their size, and
leave as a linked departure from the same gate. A delayed arrival SHALL delay its departure when the shortest turn no
longer fits.

#### Scenario: Late arrival
- **WHEN** an arrival lands 40 minutes late and its aircraft needs at least 45 minutes at the gate
- **THEN** its departure is expected no earlier than 45 minutes after the landing, at the same gate

### Requirement: Night closure
The simulated airport SHALL have no arrivals or departures in its closed hours, 00:00 to 06:00 in the sample. An aircraft
whose departure would fall in them SHALL stay at its gate overnight and leave after they end.

#### Scenario: Last arrival of the day
- **WHEN** an aircraft lands at 23:40
- **THEN** it stays at its gate until a departure after 06:00 the next morning

### Requirement: Gate chart
The system SHALL show on the overview one row per gate with a bar for each aircraft from its arrival to its departure,
labelled with both flight numbers, in the hours around the present time.

#### Scenario: Aircraft at a gate
- **WHEN** an aircraft is at gate E03 from 08:10 to 09:05
- **THEN** the row of E03 has one bar from 08:10 to 09:05 with the numbers of the arrival and the departure
