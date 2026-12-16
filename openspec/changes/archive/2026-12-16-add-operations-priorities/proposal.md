# Proposal

## Why

One fault can send the same message many times, and not every incident deserves the same urgency.
People also need clear rights. Whether an action may run now depends on its risk at that moment, not
on a fixed timetable.

## What Changes

- Add three roles: admin, user and viewer. Everyone can switch between an airport view and a
  technical view.
- Add an availability target of 99.95% for IT services, with the remaining allowance.
- Rank incidents from P0 to P3 by their effect on the airport.
- Combine repeated alerts, and notify people once for each incident.
- Evaluate the risk of each action from current conditions, such as a flight peak, and decide who
  must approve it or whether it must wait.

## Capabilities

### New Capabilities
- `roles-and-access`: the three roles, their rights and the two views
- `service-targets`: availability targets and the allowance that remains
- `alert-priority`: incident priority, noise reduction, escalation and notification
- `action-risk`: risk evaluation of an action under current conditions

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-resource-graph`, `add-incident-detection` and `add-governed-recovery`.
- **Reuse:** Keep covers part of the noise reduction and notification; its trial is on hold. Ongrid
  is a reference for roles and for suppressing alerts behind a failed connection. No
  surveyed project evaluates action risk against airport conditions.
- **Dependencies:** none.
