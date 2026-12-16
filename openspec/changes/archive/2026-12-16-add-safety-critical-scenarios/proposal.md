# Proposal

## Why

In power, airfield lighting, boarding bridges and fire protection, a wrong action can injure people.
ACO must be useful there without ever acting. A power fault also shows best why IT and equipment
belong in one model.

## What Changes

- Add a voltage dip that affects baggage handling, cooling and a server room at once.
- Add a slow loss of insulation in an airfield lighting circuit.
- Add a boarding bridge interlock fault.
- Give a fire alarm priority over everything ACO proposes.
- Add a UPS battery that overheats hours before a fire alarm in its room.

## Capabilities

### New Capabilities
- `safety-critical-scenarios`: simulated faults that receive advice only

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-equipment-scenarios`, `add-flight-context` and `add-operations-priorities`.
- **Reuse:** no surveyed project covers these airport systems.
- **Dependencies:** none.
- **Safety:** every resource in these scenarios is safety-critical or supplied by one. Inspection
  intervals come from the overview and must be checked against the current standards.
