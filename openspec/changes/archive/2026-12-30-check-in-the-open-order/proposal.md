## Why

Sending an engineer to check a cause created a second work order for the same camera and team, and the first stayed open after the repair.

## What Changes

- A check is added to the open work order for its resource, on top and with its due time.
- The step after the action is called Recovery and says whether the readings are normal again, also after work by people.
- With the result, the engineer closes the order or keeps it open for its other work.

## Impact

- `aco/actions/`, `aco/web/`.
