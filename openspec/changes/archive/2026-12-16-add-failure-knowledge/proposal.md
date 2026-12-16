# Proposal

## Why

A rising vibration does not say what is wrong. Technicians tell similar faults apart with knowledge
that is rarely written down. ACO needs this knowledge in a form it can apply and improve.

## What Changes

- Describe the known ways in which equipment fails, with symptoms, mechanism and required evidence.
- Match an incident with these descriptions and say what speaks for and against each.
- Learn from what technicians find on site.
- Measure the belt tension of the simulated conveyors, to tell a loose belt from a worn bearing.

## Capabilities

### New Capabilities
- `failure-modes`: descriptions of failures, matching and feedback

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-equipment-monitoring` and `add-governed-recovery`, whose reviews propose new
  failure modes.
- **Reuse:** AssetOpsBench (Apache-2.0) as source for the signs of a worn bearing. It has nothing on conveyors, so
  ACO writes its own descriptions. See design.md.
- **Dependencies:** none.
