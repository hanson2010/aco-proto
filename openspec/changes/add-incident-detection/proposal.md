# Proposal

## Why

One fault can raise a dozen alerts, and the loudest resource is often not the cause. ACO must
turn such a burst into one incident that names the likely cause and shows its evidence.

## What Changes

- Add repeatable simulated faults, starting with a faulty configuration change in the
  flight information system.
- Add one intake for metrics, logs, traces, alerts and changes that rejects data it cannot tie to a resource.
- Add detection of abnormal metrics against each metric's own normal range.
- Group related alerts into one incident with ranked causes, evidence and confidence.
- Show similar past incidents.
- Add a load-peak fault with similar symptoms but no change, to prove that ACO does not blame
  a change by default.

## Capabilities

### New Capabilities
- `scenario-replay`: repeatable simulated faults with known correct answers
- `event-intake`: validation, storage and retention of metrics, logs, traces, alerts and change events
- `incident-correlation`: abnormality detection, alert grouping and cause ranking

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-resource-graph`.
- **Reuse:** Keep was considered for grouping alerts and is not used, because its documentation
  describes no equipment, power or location relations and no cause ranking. ProtoForge simulates industrial
  devices, not IT services, so it does not serve this first fault.
- **Dependencies:** none.
