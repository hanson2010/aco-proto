# Proposal

## Why

Trend rules need a clear decline before they warn, and do not say when to step in. Too early wastes
parts and work; too late disturbs flights.

## What Changes

- Learn from simulated runs to detect worsening equipment, with reinforcement learning (RL).
- Advise when to step in with a simple rule. A trial showed that RL is not better here; the user agreed.
- Use the result only if it beats the trend rules on runs it has not seen.
- Keep it as advice: it can add a warning, but never hide or delay one from the trend rules.

## Capabilities

### New Capabilities
- `learned-trends`: learned detection of worsening equipment and advice on when to maintain it

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-equipment-scenarios` and `add-flight-context`. The trend rules in
  `condition-trends` stay in use and are the standard of comparison.
- **Reuse:** no project found fits, see design.md.
- **Dependencies:** none.
