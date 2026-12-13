# Proposal

## Why

A technical fault matters because of the flights and passengers it affects. Priorities, risk and
inspection times all need to know what is happening at the airport now and in the next hours.

## What Changes

- Read a simulated flight plan with gates, baggage belts and expected passengers.
- Provide the flight load that the risk evaluation uses.
- Name the flights and estimate the passengers that an incident affects.

## Capabilities

### New Capabilities
- `flight-data`: flight plan, flight load, quiet periods and affected flights

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-resource-graph` and `add-incident-detection`. `add-operations-priorities` uses
  its flight load.
- **Reuse:** arthur-airport simulates flights, passengers and bags and is a design reference. It needs
  Kafka and Neo4j, so it is not used directly.
- **Dependencies:** none.
- **Safety:** flight data is read only; ACO never changes the flight plan.
