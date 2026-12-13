# Design

## Context

Both scenarios so far concern slow services with errors, logs and traces. This change adds a fault that shows
nothing but old data, and one in which everything behind a switch falls silent. The analysis has to find both
with the settings it has today.

Figures marked "trial" were measured on 2026-12-13 with a throwaway copy of ACO and 20 seeds for each scenario.

## Goals / Non-Goals

**Goals:**
- Two further faults go through the whole loop, from the first reading to the review.
- `catalogue/analysis.json` and the code of the analysis stay unchanged.
- What the simulation gains can be used for baggage conveyors later: rising values, silence, a standby.

**Non-Goals:**
- A change of the failure paths after the standby connection has taken over.
- Finding out which part of the switch is broken.

## Decisions

### Scenarios

| Scenario | Fault at minute 10 | Senders |
|---|---|---|
| `stalled-feed` | `it:message-service:airport` stops passing on updates | Today's 13 and all 40 flight displays |
| `quiet-night` | The same, at 02:00 while no updates are due | The same |
| `pier-network` | `it:switch:dist-east` fails | Today's 13, and 4 switches, 12 displays and 8 access points behind it |
| `pier-network-no-standby` | The same, and the standby connection is broken too | The same |

- The distribution switches of all three areas also become senders in every IT scenario (see Availability).
- Neither fault ends by itself. Without an action the incident stays open.
- The failed switch has 24 silent resources behind it: the 20 devices of the requirement and the 4 access
  switches that connect them.

### Age of data
`data_age` becomes "age of the oldest update that is missing": how long a flight update has been due without
having arrived. Displays get this metric, with a limit of 30 seconds. The message service keeps it and also gets
`waiting_updates`, the number of updates it has not passed on.

If no update is due, none is missing, so the age stays at 0. A quiet night therefore needs no exception in the
analysis. Alternative: the time since the last update. Rejected, because it rises in every quiet night, and the
analysis would need to know the flight plan.

The processor, response time and error figures of all servers stay normal. Only age and waiting updates show the
fault.

### What the simulation gains

| Addition | Where | Meaning |
|---|---|---|
| `rise` with `per_s` and `clears_s` | Effect of a fault | The value rises each second and falls back within `clears_s` after the fault has ended |
| `silent` | Effect of a fault | The resource sends nothing while the effect is active |
| `flight_updates: "none"` | Scenario | Metrics marked `needs_updates` in `usual.json` are 0 |
| `use_standby`, undone by `use_main` | Operation | Ends the fault only if the standby itself has no fault |

Because the rehearsal works on a copy of the plant, it knows a broken standby connection. Operations that fail
unexpectedly stay hidden from it, as today.

### Standby
A new relation type `STANDBY_FOR` connects a resource with the one it can replace. It carries no failures, so
`impact` and `causes` do not change. In the sample airport each `it:network-link:…-standby` is the standby of the
distribution switch of its area: it connects the access switches directly to core switch B.

Alternative: a field with the ID. Rejected, because the IDs in fields are not checked when data is loaded.

`use_standby` needs exactly one standby with the status "standby". If there is none, the runbook does not fit and a
work order is created.

### Runbooks

| Runbook | Fits | Step | Undo | Tier |
|---|---|---|---|---|
| `restart-message-service` | Message service, degraded | Restart it | None | T2 |
| `use-standby` | Switch, silent | Change to its standby | Change back | T2 |

- Both state `interrupts: true`. The switch may still work while only its data is missing, so the change could
  interrupt what is behind it.
- Both wait 120 seconds and then check for 120 seconds.
- A runbook can have `repair`: steps for people, because the action only works around the fault. They form a work
  order when the recovery is verified, and also when the rehearsal fails. For `use-standby`: check power and ports on
  site, replace the switch.

### Expected results

| | `stalled-feed` | `pier-network` |
|---|---|---|
| Incident opens after | 60 s | 30 s |
| Priority | P0, displays failing | P1, displays at risk |
| Alerts | 42 in one incident | 1, with 24 resources behind it |
| First-ranked cause | Message service, degraded, 0.80 | Switch, silent, 0.80 |
| Second | A display, 0.45 | An access switch, 0.52 |
| Risk of the action | High: it has no undo, its target is P0, and it interrupts services that still work | Medium |
| People | A user or admin confirms the cause, two admins approve | A user or admin confirms the cause, one admin approves |
| Incident closes, if people decide at once | 6 min after the fault | 5.5 min after the fault |

All values come from the trial and were the same for all 20 seeds. The configuration fault and the load peak gave
the same results as before. With the broken standby connection the rehearsal failed with every seed and a work order
was created. The quiet night gave no incident.

### A person confirms both causes
A score of 0.85 is needed to act without confirmation. Both faults reach 0.80, because there are no logs or traces
that support them. This is right: a broken main connection or power circuit would make the same devices silent. The
limit is therefore not lowered, and no points are added for the number of silent devices.

### Availability
- Passengers see old data as a failure. `data_age` joins the metrics in `targets.json`, and the message service
  joins what measures the three display services. The stalled feed then costs 3 minutes with a quick approval and 14
  without.
- A pier whose displays are all silent must not count as available. The distribution switch of each area joins what
  measures its displays. It has none of the listed metrics, so a new rule applies: such a resource only has to send
  data, and a minute without any is unknown.

Alternative: every display measures the service. Rejected, because one broken display would then make the whole
service unavailable.

### Output
42 alerts of one kind hide everything else. `incident` shows the first 3 alerts of each type and metric and then how
many more there are. Affected resources, failure paths and the impact in a review are shortened in the same way. `--json`
contains all of them.

### Older databases
No table changes. The new relations are known after the airport has been loaded again. Until then `run` refuses the two
pier scenarios and names the command to load it.

### Results
The built scenarios gave the expected results above with all 20 seeds each. A silent pier counts as 1 unknown minute
with a quick approval and as 14 without a working standby. The full load is unchanged: the slowest step takes 0.60 s of
the 5 s available.

## Risks / Trade-offs

- [Waiting for a person costs time in a clear case] → A user can confirm, and the message is sent within 60 seconds.
  The time is visible in the review.
- [Restarting the message service always needs two admins, also at night] → This follows from the risk rules. At low
  flight load it is medium risk: one admin.
- [The failure paths still lead through the failed switch after the change to the standby] → A second fault in the
  same run could be explained wrongly. The work order for the repair stays open as a reminder.
- [The age of data needs a check that compares the source with the displays] → The simulation supplies it. A real
  airport would need such a check.
