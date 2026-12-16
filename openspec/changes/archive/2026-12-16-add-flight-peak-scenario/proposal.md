# Proposal

## Why

A flight peak makes many systems look abnormal at once. The most harmful answer would be to undo a
change that has nothing to do with it, or to overlook a real fault hidden by the peak.

## What Changes

- Add a flight peak that strains the flight information services, cooling and power together.
- Add the same peak with a faulty change hidden in it.

## Capabilities

### New Capabilities
- `flight-peak-scenarios`: one flight peak across both domains, with and without a real fault

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-it-scenarios`, `add-safety-critical-scenarios`, `add-passenger-flow` and
  `add-cooling-advice`.
- **Dependencies:** none.
