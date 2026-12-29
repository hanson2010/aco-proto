## Why

Collection points stood between ACO and the controllers in the airport model without a use of their own, and were hard to explain.

## What Changes

- The resource type, its three resources, the field `collected_by` and the group in "Who speaks for whom" are gone: ACO asks the controllers.
- Applications have a measuring-point file each; displays are answered for by the application that feeds them.
- When nothing answers any more, the incident and the overview name the switch that connects ACO (`connects_aco`).
- A database with resources of an unknown type is refused with the commands that load the airport again.

## Impact

- `catalogue`, `aco/collection`, `aco/signals`, `aco/simulation`, `aco/web`, texts, docs. Measuring-point files have no `collected_by`.
- Airport and measuring points have to be loaded again. Incidents that name a removed collection point cannot be shown any more.
