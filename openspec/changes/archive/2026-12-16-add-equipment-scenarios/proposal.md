# Proposal

## Why

The equipment functions need faults with a known answer. Two kinds of equipment are needed to show
that a new one is added by description only.

## What Changes

- Add a baggage conveyor whose bearing wears out over 7 days, and two similar-looking faults.
- Propose the standby line for a worn conveyor, and verify the change by the sorting result.
- Add an escalator whose drive chain wears, which receives advice only because people ride on it.
- Show in the sample airport how baggage flows, so that a conveyor fault reaches the sorting service.

## Capabilities

### New Capabilities
- `equipment-scenarios`: simulated equipment faults and their expected results

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-equipment-monitoring`, `add-failure-knowledge` and
  `add-operations-priorities`.
- **Reuse:** none. ProtoForge and Industrial-AIOps could supply equipment data and diagnosis, but ACO already
  has both since `add-equipment-monitoring` and `add-failure-knowledge`.
- **Dependencies:** none.
- **Safety:** all equipment is simulated. Escalators are safety-critical.
