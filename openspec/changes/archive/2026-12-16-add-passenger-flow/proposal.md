# Proposal

## Why

Queues and crowded areas are what passengers notice, and they drive cooling, lighting and staffing.
ACO needs to see them and look a short time ahead.

## What Changes

- Read simulated counts of people, queues and waiting times for each area.
- Forecast them for the next 30 minutes from the flight plan and recent counts.
- Advise people in the airport view when an area is about to become crowded.

## Capabilities

### New Capabilities
- `passenger-flow`: counts, forecast and advice for each terminal area

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-flight-context` and `add-operations-priorities`.
- **Scope:** security screening and check-in queues are not covered.
- **Reuse:** no surveyed project was chosen for this; arthur-airport's passenger simulation is a
  design reference.
- **Dependencies:** none.
