# Proposal

## Why

Two IT scenarios on one system cannot show that the analysis works in general. Faults of a
different kind are needed: one without any error message, and one in which many systems go silent.

## What Changes

- Add a stalled flight data feed, in which every server looks healthy but the data is old.
- Add a network failure in one pier, in which many devices stop sending data at once.
- Let a resource have a standby that an approved action can switch to.
- Require all IT scenarios to pass with the same settings.

## Capabilities

### New Capabilities
- `it-scenarios`: further simulated IT faults and their expected results

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-incident-detection`, `add-governed-recovery` and `add-operations-priorities`.
- **Used by:** `add-equipment-scenarios` can use the standby and the silence of devices.
- **Scope:** departure control and security screening are excluded from all IT scenarios.
- **Dependencies:** none.
