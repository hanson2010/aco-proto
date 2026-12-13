# Proposal

## Why

The survey in `docs/research/open-source-survey.md` is based on documentation only. Three
projects could replace code ACO would otherwise write, so they need a short hands-on trial
before that code is written.

## What Changes

- Try Keep on the first IT fault and decide whether it can supply notifications.
- Try ProtoForge and Industrial-AIOps on one simulated conveyor and decide whether they
  supply the baggage scenario's data and diagnosis.
- Record each decision in the survey.

No ACO behaviour changes, so this change has no spec deltas.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- **Third-party software:** the trials run Keep, ProtoForge and Industrial-AIOps. Each needs
  the user's approval first. Trials run in `trials/`, which git ignores.
- **Order:** nothing waits for the Keep trial. `add-incident-detection` groups alerts and
  `add-operations-priorities` designs simulated notifications without it; Keep could later supply real
  channels. The other two can wait until the baggage scenario is proposed. `add-resource-graph` does not depend on any of them.
