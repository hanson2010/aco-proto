## Why

"Without actions" and "What ACO may do" sat side by side on the simulation page as if they were the same kind of choice.
One belongs to a run and makes it a comparison run; the other applies to ACO in every run. "Only advise" also read like
"without actions", although ACO still proposes and rehearses actions then. Fixed limits also make a comparison run, and
nothing led from a comparison run to "Compare two runs", which offered any two runs and refused most pairs.

## What Changes

- The start form groups "Fixed limits only" and "ACO proposes no actions" as a comparison run, not counted in the
  figures, and says where it is compared. The runs list names comparison runs and offers "Compare with run N".
- The card "What ACO may do" says that it applies to every run and what "Only advise" does; for a comparison run shown,
  that the choice does not apply there.
- "Compare two runs" offers only pairs that can be compared, with the settings that differ; the mode is named "Mode at
  the start".

## Impact

- `aco/reviews/service.py` (pairs), `aco/web/views.py`, `aco/web/pages/pages.js`, `aco/web/pages/app.js`, texts, README.
