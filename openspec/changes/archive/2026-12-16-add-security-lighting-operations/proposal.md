# Proposal

## Why

The requirements name the perimeter, access control and lighting in buildings, but no scenario covered them. Nothing showed
how ACO helps the Airport Operations Center (APOC), where unrelated problems arrive at the same time.

## What Changes

- Add a fence with four controllers and twelve sections, twelve staff doors with three controllers, an access control system,
  readings of the terminal lighting, and an APOC with an operations overview and six screens.
- Add eight scenarios, and merge and reorder the scenario groups.
- Add the cause kind `reported` for events that a resource reports, such as an intrusion.

## Capabilities

### New Capabilities
- `perimeter-and-access`: fence, staff doors and access control system
- `terminal-lighting`: failed circuits and a wrong schedule
- `operations-center`: old data on the screens of the APOC, and several problems at the same time

### Modified Capabilities

None.

## Impact

- **Fire alarms stay the only alarms that stop actions.** An intrusion is a metric with `"shows": "report"`, not `alarm`,
  because the panels of fire alarms block every action in their area.
- **Doors and fence are safety-critical**, so ACO only gives advice. It can undo a setting of the access control system, which
  operates no door.
- **Operations overview:** it depends on the airport operations database only, so the risk of restarting the message service
  is the same as before.
- **Not covered:** security screening, cameras as resources, patrol records, and false alarms of the fence.
