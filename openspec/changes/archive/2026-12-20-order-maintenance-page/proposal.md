## Why

The maintenance page showed a "Fire alarms" card as if fire alarms were maintenance work, without saying that the alarm
itself is an alert with its incident. Its cards on the right were not in the order in which they are acted on.

## What Changes

- The card says where a fire alarm stops ACO's actions, links each alarm to the incident that it opened, and keeps the
  admin's "The area is safe". Areas without an alarm are in a fold.
- The overview banner of a fire alarm links to its incident and says that ACO acts on nothing there.
- Right column, most urgent first: fire alarm stops, inspections, follow-up work, maintenance windows.

## Impact

- `aco/web/views.py`, `aco/web/pages/pages.js`, texts, help, README.
