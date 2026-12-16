# Design

## Context

ACO knows the flights, but not how many people are in an area. Passenger numbers in the flight plan are planned
numbers. The five monitored areas already have an occupancy limit: two halls, baggage reclaim and two piers.

Figures marked "trial" were measured on 2026-12-13 with a simple model of people on 20 generated days. They show which
method is better, not how a real terminal behaves.

## Goals / Non-Goals

**Goals:**
- Show the number of people in each area now and for the next 30 minutes.
- Warn before an area becomes crowded, and name the flights that cause it.
- Give `add-cooling-advice` a forecast of people for each area.

**Non-Goals:**
- Queues at check-in and security screening.
- Images, ways of single persons, or any data about a person.
- Changing gates or staff. ACO only advises.

## Decisions

### Counters
A new IT component type `people-counter`, one for each area. Its readings use the existing path for metrics.

| Metric | Areas | Every |
|---|---|---|
| People | All five | 5 min |
| Queue length, waiting time | Piers (boarding) and baggage reclaim (waiting for bags) | 5 min |

A silent counter raises the existing alert for missing data. The area then shows "unknown" and the time of the last count.

### No personal data
A count may contain only area, metric, value, unit, time and quality. A record with any other field is refused as a
whole. Only the time, the source and the names of the fields are recorded, never their content. The existing quarantine
stores the content of other rejected data, so counts do not use it.

### Forecast
People in an area follow from the flights: when passengers of a flight enter and leave it. These times are in
`catalogue/flights.json` and are assumptions.

| Method | Mean error of the piers after 30 min (trial) | Baggage reclaim |
|---|---|---|
| The number stays as it is now | 149 people | 100 |
| From the flight plan | 61 | 34 |
| From the flight plan, scaled to the present count | 56 | 42 |

The flight plan alone is used: scaling helps little in the piers and does harm elsewhere.

- **Range:** it covers 90% of the errors of earlier forecasts for this area. With less than one day of forecasts, a range of
  ±25%, at least ±50 people, is used and marked as an assumption.
- **Surprise:** if the present count is outside the range that was forecast for now, the forecast is marked as unsure.
- **Old flight data:** there is no forecast, only the present counts.
- **Accuracy:** every forecast is kept for 30 days, so that its error can be shown.

### Advice before crowding
When the middle of the forecast exceeds the limit of an area, ACO gives advice: area, expected time, highest number,
the flights with most passengers in that time, and possible measures from `catalogue/crowding.json`.

- It is no incident, because nothing is broken. It appears in `areas` and in the airport view of `incidents`.
- Users and admins receive one message for each area and crowding, not one for each forecast.
- It ends when the forecast stays below the limit for 15 minutes.

In the trial, a usual peak filled a pier with up to 1,512 people; its limit is 1,800. So usual days give no advice.

### Scenario `crowded-pier`
Six additional departures leave the east pier within 30 minutes. In the trial this gave 1,890 to 2,631 people. A second
version delays them by one hour; the forecast must then move by one hour too.

### Commands

| Command | Does |
|---|---|
| `areas` | Shows people, queue, waiting time, age of the count and forecast for each area |
| `areas AREA` | Also shows the flights, the advice and the accuracy of earlier forecasts |

### Place in the program

| Part | Place |
|---|---|
| Counts, refusal, forecast, accuracy | `signals` (`passengers.py`, new tables) |
| Advice and messages | `incidents` |
| Simulated people | `simulation` |

## Checks

| Check | Extent |
|---|---|
| While building | Tests of the changed areas |
| `crowded-pier`, both versions | 5 seeds |
| Usual day without advice | 5 seeds |
| IT scenarios | 3 seeds, unchanged |
| Full test suite | Once, at the end |

Results of 2026-12-13:

| Check | Result |
|---|---|
| `crowded-pier`, `crowded-pier-delayed` | As expected with 5 of 5 seeds each; advice 25 to 50 minutes before the count passed the limit |
| Two usual days | No advice with 5 of 5 seeds |
| Mean error of the forecast after 30 minutes on usual days | Piers 42 to 55 people, baggage reclaim 33 to 42, arrivals hall 24 to 29, departures hall 22 to 70 |
| Counts within the forecast range | 80 to 93% |
| IT scenarios | Unchanged with 3 seeds |
| Slowest step of the crowding check | 0.06 s |
| Full test suite | 458 tests passed in 22 minutes |

Differences from the plan above: a refused count is listed in `quarantine` with the names of its wrong fields but without
its content. `crowded-pier` lasts 150 minutes and `crowded-pier-delayed` 210.

## Risks / Trade-offs

- [The simulated people follow nearly the same rules as the forecast, so the accuracy is better than in reality] → They
  differ in arrival time and in the share of passengers who come. Real counts are needed to state a real accuracy.
- [A wrong time in the flight plan makes the forecast wrong] → A count outside the range marks it as unsure.
- [Advice may come too often near the limit] → One message for each crowding.
