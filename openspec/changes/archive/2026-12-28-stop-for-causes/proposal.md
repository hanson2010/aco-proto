## Why

A run stopped only when an action needed a decision. For an unknown cause, or one that only the learned method found, it
went on, and a fast run ended before anybody could look. The person who confirms a cause also saw only the ranking, not
what earlier incidents say.

## What Changes

- A run can also stop once for each incident whose cause a person has to confirm: on by default on the simulation page,
  `run --ask-cause` on the command line.
- The message of the stopped run and the page of the incident show a calculated cause from the ranking and similar earlier
  incidents, with its reasons. It never confirms anything by itself.
- The figures count at least 3 minutes for such a confirmation, as for an approval.

## Impact

- `aco/incidents/experience.py` (new), `aco/incidents`, `aco/actions` (tables `actions_ask`, `actions_asked`),
  `aco/simulation`, `aco/reviews/figures.py`, `aco/web`, texts.
