# Proposal

## Why

The overview lists resources by kind, but some questions concern places: which gates, halls or rooms a failure reaches.
A 3D model stays left out (overview-coverage.md); flat plans answer these questions with less effort.

## What Changes

- Add `catalogue/plans.json`, written by `tools/make_sample.py`: a site plan, the airfield with its fence, and one plan for
  each hall, pier, baggage area, server or network room, the operations center and the plant rooms.
- Add a plan card to the overview. Shapes show the state of their resource; a place shows the worst state of what is in it.

## Capabilities

### New Capabilities
- `airport-plans`: flat plans of the airport on the overview

### Modified Capabilities

None.

## Impact

- **Code:** `aco/web/plans.py` reads the file; the `names` answer carries the plans. The pages draw them as SVG.
- **Reuse:** none of the surveyed projects draws plans of places; the existing diagram code is reused for style and clicks.
- **Dependencies:** none.
