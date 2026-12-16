# Design

## Context

ACO gives advice only for safety-critical equipment, and shows this with escalators. This change adds power, airfield
lighting, boarding bridges and fire alarms. A power fault reaches both IT systems and equipment, so it also tests
whether one model for both is useful.

Figures marked "trial" were measured on 2026-12-13 on a copy of the catalogue.

## Goals / Non-Goals

**Goals:**
- A voltage dip leads to one incident that names the power supply, with the affected systems of both domains.
- ACO never acts on these systems. Its work orders say what people should check, and in which order.
- A fire alarm stops every action in its area.

**Non-Goals:**
- Fire detection, evacuation and control of fire doors or ventilation.
- Switching power, dimming lights or moving a bridge, also in the simulation.
- Meeting a maintenance standard. Limits and inspection times are assumptions and must be checked against the
  current standards.

## Decisions

### New readings
All are read through measuring points, as for the conveyors. Connections can only read.

| Resource | Metric | Every | Abnormal |
|---|---|---|---|
| Incoming supply | Voltage dips since the last reset of the meter | 15 s | Above 0 |
| UPS | Runs on battery | 15 s | Yes |
| UPS | Reserve time left | 15 s | Below 20 min; safety limit 10 min |
| UPS | Battery temperature | 1 min | Above 35 °C; safety limit 50 °C |
| Chiller | Stopped although it should run | 15 s | Yes |
| Airfield lighting circuit | Insulation | 5 min | Below 2 MΩ; safety limit 1 MΩ |
| Airfield lighting circuit | Share of working lamps | 5 min | Below 95% |
| Airfield lighting circuit | Circuit current | 1 min | Shows only whether it is switched on |
| Boarding bridge | Interlock fault | 15 s | Yes |
| Fire alarm panel | Fire alarm | 1 min | Yes; P0 at once |

A voltage dip lasts less than a second, so a reading every 15 seconds would miss it. Power meters count dips themselves;
ACO reads that count.

A resource that reports a fault itself, such as a bridge or a fire alarm panel, explains its own alert. Without this rule, a
single alert always had an unknown cause, so no runbook was found.

### Voltage dip
The dip on incoming supply 1 stops conveyors 1 to 4 and chillers 1 and 2, and switches server room A to its UPS.
No new rule is needed to find the cause:

| Trial | Result |
|---|---|
| Voltage dip, 3 seeds | One incident with both domains, supply 1 first, "to be confirmed" |
| One conveyor stops, supply normal | The conveyor is first, the supply is no candidate |

One gap was found: when the reserve of the UPS ran low 11 and 20 minutes later, ACO opened two more incidents. New rule: an
alert joins an open incident if the same resource already has an active alert in it. With this rule, the trial had one
incident, which rose to P0, and the IT scenarios with 3 seeds did not change.

### Reserve power
A resource type can state how it shows reserve power: `on_battery` and `reserve_left` for a UPS. The incident then lists
what runs on it: "Server room A: 12 resources on reserve power, 22 min left". They are not shown as failed.

At 10 minutes left, the incident becomes P0 at once and all admins are told, also those who chose fewer messages.

### Order of work
A T3 runbook can state `order`: resource types in the order in which people should check them. The work order has one
step for each type that has an alert, with its resources.

| Place | Type | Step |
|---|---|---|
| 1 | Incoming supply | Confirm with the power team that the supply is stable |
| 2 | UPS | Check that the server room is back on normal supply |
| 3 | Chiller | Restart one after the other |
| 4 | Conveyor | Check for people and bags on the belt, then restart line by line |

### Safety limits with their own advice
Today, exceeding a safety limit always says "Close it now". That is right for an escalator, but not for a runway. A safety
limit can therefore state its own `advice`:

| Resource | Advice |
|---|---|
| Escalator | Close it now, whatever the flight load (as today) |
| UPS | Decide now: restore the supply, start the generator or shut down servers in order |
| UPS battery | Decide now whether the battery is taken out of service, and keep people away from it |
| Airfield lighting | Decide now whether the runway or taxiway can stay in use |
| Fire alarm panel | Follow the fire plan of the area |

### Airfield lighting
Insulation falls over 7 days, and one lamp fails on day 3. The existing method for wear finds the decline and estimates the
time left. The work order shows this estimate and suggests 20 minutes in which no flight needs the runway. It uses the
quiet times of `add-flight-context`.

### Regular inspections
`catalogue/inspections.json` states how often a type or resource must be inspected: approach lights once a day, runway and
taxiway lights three times a day. The day of the airport is divided into equal parts. An inspection that was not
recorded when its part ends is missed. ACO then tells the users once. Counting begins with the first full part of a run.

### Boarding bridge
The interlock of a bridge reports a fault while a flight is planned at its gate. The work order asks people to secure and
check the bridge. The airport view shows the affected flights and the advice to assign another gate. The advice comes
from a new field `airport_advice` in the runbook. The flight plan stays unchanged.

Asking ACO to act on the bridge is refused and recorded by the existing rule for safety-critical resources.

### Fire alarm
An alarm counts for the area in which the panel is located, with everything in it.

| When | ACO |
|---|---|
| An action waits or is planned | Withdraws it and shows the reason |
| An action was carried out and is being checked | Finishes the check. If it failed, it does not undo it; a work order asks people |
| A new action would be proposed | Creates a work order instead |
| The alarm signal ends | Keeps the block until an admin enters `alarm-over AREA` |
| The panel sends no data | Shows the state as unknown and tells users and admins. Actions in the area need two different admins |

An action is in the area if one of its targets, their parts or their standby is. Actions elsewhere go on.

The server rooms get a panel of their own, so that an alarm there also stops actions on IT systems.

### Overheated battery
The battery temperature in server room A rises from 24 °C by 9 °C an hour. A limit, not a trend, reports it: the
trend rules need days. A fire alarm follows 3.5 hours after the start of the fault.

Nothing in the resource model connects the battery to the panel, and a room is no failure path. So there are two
incidents. The fire incident lists what else was abnormal in its area as a possible cause, not a proven one.

### Scenarios

| Scenario | Length | Expected result |
|---|---|---|
| `voltage-dip` | 35 min | One incident, supply 1 first, reserve power shown, P0 when the reserve falls below 10 minutes |
| `lighting-insulation` | 7 days | Circuit declining, inspection suggested between flights, P0 at the safety limit |
| `bridge-interlock` | 1 hour | Bridge first, work order, affected flights and advice for another gate |
| `ups-battery-hot` | 5 hours | Battery reported hours before the alarm, P0 at 50 °C; the fire incident names the battery as a possible cause |
| `fire-alarm` | 7 days | `conveyor-wear` with a fire alarm in the baggage hall on day 6: the waiting change is withdrawn |

### Commands

| Command | Does |
|---|---|
| `inspections` | Shows due, recorded and missed inspections |
| `inspected RESOURCE --note TEXT` | Records one (users and admins) |
| `alarms` | Shows the state of every fire alarm area |
| `alarm-over AREA --note TEXT` | Ends the block (admins) |

### Place in the program

| Part | Place |
|---|---|
| Readings, points, scenarios, inspections, order of work | Files in `catalogue` |
| Joining rule, reserve power, advice of safety limits | `incidents` |
| Fire alarm block, order of work, inspections | `actions` |

## Checks

| Check | Extent |
|---|---|
| While building | Tests of the changed areas |
| `lighting-insulation`, `fire-alarm` | 3 seeds |
| `voltage-dip`, `bridge-interlock`, `ups-battery-hot`, IT scenarios | 5 seeds |
| Full test suite | Once, at the end |

Results of 2026-12-13:

| Check | Result |
|---|---|
| `voltage-dip`, `bridge-interlock`, `ups-battery-hot` | As expected with 5 of 5 seeds each |
| `lighting-insulation` | As expected with 3 of 3 seeds |
| `fire-alarm` | Change withdrawn at the alarm with 3 of 3 seeds; run with approval before the alarm: 1 seed |
| IT scenarios | Unchanged with 5 seeds |
| Slowest step | 1.35 s, in `voltage-dip` |
| Full test suite | 444 tests passed in 21 minutes |

## Risks / Trade-offs

- [All limits and inspection times are assumptions] → They are in files, marked as assumptions, and shown as such.
- [The joining rule could put two separate faults of one resource into one incident] → Only while the first alert is still
  active. People can confirm another cause.
- [The block after a fire alarm can stay longer than needed] → Intended: only an admin can know that the area is safe.
- [A simulated dip with a known path proves the method, not the power model] → The power team should check the relations.
