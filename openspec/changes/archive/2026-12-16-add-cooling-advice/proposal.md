# Proposal

## Why

Cooling is one of the largest uses of energy in a terminal and is often set for the worst case. It
can follow demand, as long as comfort comes first and a person stays in charge.

## What Changes

- Propose new cooling settings every 30 to 60 minutes for approval by an admin.
- Leave all fast control to the equipment's own controllers.
- Restore the earlier settings when comfort suffers.
- Add a chiller that slowly loses efficiency on a busy day.

## Capabilities

### New Capabilities
- `cooling-advice`: proposed cooling settings, comfort limits and energy results

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-equipment-monitoring`, `add-failure-knowledge`, `add-passenger-flow` and
  `add-operations-priorities`.
- **Reuse:** Brick may supply type names for cooling equipment.
- **Dependencies:** none.
- **Safety:** settings are changed only in the simulation and only after approval.
