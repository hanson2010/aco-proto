# Proposal

## Why

Work on equipment in an area that is about to become crowded takes that equipment away when it carries the most load, and
puts technicians among the passengers. ACO forecasts crowds 30 minutes ahead, so it can tell before such work begins.

## What Changes

- When an area is expected to become crowded, name the announced maintenance there that would begin before the crowd has
  gone, and tell admins and users once.
- Add `maintenance --postpone N` and a Postpone button: the maintenance waits until the area is no longer crowded, then
  begins and lasts as long as announced.
- The measures for crowding are those of operations and maintenance: postpone work, check the equipment under load, have a
  technician stand by.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `passenger-flow`: maintenance that waits for a crowd

## Impact

- **People decide:** ACO never postpones maintenance by itself.
- **Alerts:** maintenance that waits has not begun, so the alerts of its resources open incidents as usual.
- **Database:** the incidents area gets version 12: the maintenance keeps what it waits for and when it was announced for.
- **Scenarios:** the crowded pier scenarios and the fence intrusion are no longer offered; the tests keep them. The
  operations center scenario has water in a cable joint of the runway edge lights instead of an intrusion: still P0,
  with the cause left to people to confirm. A scenario's score looks at the incident with the expected priority when no
  incident has the expected cause.
