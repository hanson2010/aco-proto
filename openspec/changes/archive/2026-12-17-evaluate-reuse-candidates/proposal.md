# Proposal

## Why

The survey in `docs/research/open-source-survey.md` named three projects that come close to parts
of ACO. ACO does not run or link them, but their design can show what ACO is missing.

## What Changes

- Read the source and design documents of Keep, ProtoForge and Industrial-AIOps.
- Record what ACO can learn from each, ranked by value and effort, in
  `docs/research/open-source-lessons.md`.
- Change their verdicts in the survey from "trial" or "option" to "reference".

No ACO behaviour changes, so this change has no spec deltas. Lessons worth building become changes
of their own.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- **Third-party software:** none is installed, run or copied. Files are read on GitHub.
- **Order:** `add-incident-detection` and `add-operations-priorities` do not wait for this change.
