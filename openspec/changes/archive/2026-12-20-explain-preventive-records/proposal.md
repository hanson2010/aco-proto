## Why

The reviews page offered Accept and Decline on every preventive record without saying what either does. Only failure
modes are lessons for ACO; the other kinds (inspections, rule changes, drills, capacity) are work for people about the
incident, and that work is decided and followed on the maintenance page.

## What Changes

- Each review opens on its own page, like an incident: the document and its lessons. The reviews page lists the
  reviews, then the LLM, figures and comparisons. A review page shows only failure modes, as lessons. Each says what accepting does, that ACO then watches whether the
  fault comes back, and that declining changes nothing and keeps the reason. A lesson whose fault came back says so.
- The maintenance page shows proposed work with "Create the work" (owner, due date) and "Not needed" (reason), then the
  follow-up work already created.
- The review document lists lessons and proposed work separately.

## Impact

- `aco/web/views.py`, `aco/web/pages/pages.js`, `aco/reviews/commands.py`, texts, expected review outputs.
