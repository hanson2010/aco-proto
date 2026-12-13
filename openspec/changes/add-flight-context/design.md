# Design

## Context

Today each scenario states the flight load directly, and the airport view of an incident says "Flights and passengers:
not known yet". This change adds a simulated flight plan. The flight load, the affected flights and the quiet times
then come from it.

All numbers in this design are assumptions for the sample airport and are kept in files.

## Goals / Non-Goals

**Goals:**
- An incident names the flights it can affect and estimates their passengers.
- The flight load comes from the flight plan, and existing scenarios keep their results.
- A work order can suggest a time at which no flight needs the equipment.

**Non-Goals:**
- Check-in, security screening and personal data.
- Counts of people in areas. They follow in `add-passenger-flow`.
- Changing gates, belts or times. ACO only reads the plan.
- New fault scenarios. The boarding bridge follows in `add-safety-critical-scenarios`.

## Decisions

### The flight plan
A flight has a number, arrival or departure, planned and expected time, gate, baggage belt (arrivals only) and expected
passengers. Its status (on time, delayed, landed or departed) follows from its times. The airline is invented.

The simulation writes the plan from 3 hours before the scenario to 25 hours after it, so that quiet times can be
found at its end. It uses its own random numbers; the readings of existing scenarios therefore stay the same.

| Flight load | Flights per hour in the sample | Limit |
|---|---|---|
| Low | 2 | Below 5 |
| Normal | 8 | 5 to 11 |
| Peak | 16 | 12 and more |

In the sample scenarios, `flights` replaces `flight_load`, with the same periods. It tells the simulation how many
flights to plan, and ACO calculates the load from the flights, for each full hour, from expected times. Delays can move
the load of an hour across a limit, as in a real airport. A scenario can still state `flight_load`; it then has no plan.

10% of the flights are delayed by 15 to 60 minutes. Each change of time, gate or belt is stored with its time, and the earlier value stays.

### What a flight needs
`catalogue/flights.json` states what a flight needs and when:

| Flight | Needs | From | Until |
|---|---|---|---|
| Departure | Its gate and the equipment there | 45 min before | Departure |
| Departure | Baggage sorting | 120 min before | 20 min before |
| Departure | Flight displays of its pier, announcements | 120 min before | Departure |
| Departure | Flight displays in the halls, escalators | 120 min before | 30 min before |
| Arrival | Its gate and the equipment there | Arrival | 30 min after |
| Arrival | Its baggage belt, baggage delivery | 10 min after | 45 min after |
| Arrival | Flight displays in the halls | 30 min before | 45 min after |
| Arrival | Escalators | Arrival | 45 min after |
| Both | Runway | 5 min before | 5 min after |

### Affected flights
An incident lists flights in two groups:

| Group | Flights that |
|---|---|
| Affected | need a service while it is unavailable, or a gate or belt whose own equipment has an alert |
| Could be affected | need anything else that depends on the alerting resources, within the next 3 hours |

- Affected flights count from the beginning of the fault to 3 hours from now.
- A broken boarding bridge or belt lists only the flights at that gate or belt.
- Wear and missing readings do not prove a failure, so their flights "could be affected".

The airport view shows the number of flights, the sum of their passengers "(estimated)" and the next three flights.
`--json` gives all. A closed incident lists only the flights that were affected until it closed.

The flights do not change the priority of an incident. The priority already follows from the service.

### Quiet times
`quiet RESOURCE --minutes N` returns the next period of at least N minutes within 24 hours in which no flight needs the
resource. If there is none, it says so and shows the longest one.

A runbook states in `quiet_time` how many minutes the work needs: 120 for a conveyor and 180 for an escalator in the
sample. Its work order then suggests:

1. The next period without flights of that length.
2. If there is none, the next time with low flight load, as today.
3. If there is none either, it says that no quiet time is known.

Baggage sorting and escalators are needed by nearly all flights, so they usually get the second answer.

### Old flight data
The simulation confirms the plan every 5 minutes. After 15 minutes without data, the flight load is unknown. The risk
rules already treat an unknown load like a peak. The list of flights stays visible with a warning and the age of the data.

In `stalled-feed`, the flight data of ACO stops too, because it arrives through the same message service. If its action
waits for more than 15 minutes after the fault, the risk rises and a second admin is needed.

### Commands

| Command | Shows |
|---|---|
| `flights` | Flights of the next 3 hours, the flight load and the age of the data |
| `flights --gate GATE`, `--belt BELT`, `--hours N` | Only these flights, or another length |
| `flights NUMBER` | One flight with all its changes |
| `quiet RESOURCE --minutes N` | The next quiet time |

### Place in the program

| Part | Place |
|---|---|
| Plan, changes, load, quiet times | `signals` (`flights.py`, three new tables) |
| Affected flights, airport view | `incidents` |
| Quiet time in work orders | `actions` |
| Writing the plan and the delays | `simulation` |

Databases of the previous version keep their records. Earlier runs have no plan; their stored flight load still counts.

## Checks

Measured on 2026-12-13:

| Check | Result |
|---|---|
| IT scenarios, 5 seeds each | Unchanged, also `stalled-feed`, whose action was approved within the 15 minutes |
| `conveyor-wear` with actions, 3 seeds | Unchanged |
| `escalator-chain`, 3 seeds | As expected |
| Flight load of one week, 40 seeds | Delays moved 0.2% of the hours beyond a limit |
| Gates and belts of one week, 40 seeds | 7% of the uses overlap with the next flight, mostly at gates |

## Risks / Trade-offs

- [Passengers are planned numbers, not counts] → They are marked as estimates.
- [The times for which a flight needs something are assumptions] → They are in one file, and airport staff should check them.
- [At a peak, an IT fault can list many flights] → The view shows the number, the passengers and three flights.
- [Few random runs can miss a rare fault] → Scenarios with a doubtful result get more seeds.
