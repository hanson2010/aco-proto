# Design

## Context

ACO knows the equipment of the airport, but has no readings of it. This change reads the 12 baggage conveyors, as the
first part of the baggage handling system (BHS), and finds slow wear. Cooling and escalators use the same way in.

Figures marked "trial" were measured on 2026-12-13 with throwaway code. The wear used there raises vibration by 70% to
75% and motor current by 8% in 7 days.

## Goals / Non-Goals

**Goals:**
- Readings of equipment arrive in the same form as IT data.
- Wear is found days before a limit is reached, without false warnings when more baggage is carried.
- A new equipment system needs only new files in the catalogue.

**Non-Goals:**
- Naming the worn part. This follows in `add-failure-knowledge`.
- Belt tension, light-barrier misses, waiting bags, sorting success, fault codes and the sorting target of 99.5%. They
  follow in `add-equipment-scenarios`, as descriptions only.
- Analysis while `collect` reads in real time. Its readings are stored; analysis runs in simulated runs.
- Connection to real equipment.

## Decisions

### Own reading code instead of a library
ACO gets its own small reader for Modbus TCP (functions 1 to 4) and for BACnet/IP (`ReadProperty` of the present value).
In the trial, both readers and their simulated counterparts took about 60 lines and 0.1 ms for each request on the
same computer. No package is added.

Alternatives: pymodbus and BACpypes3, or ProtoForge and Industrial-AIOps. Rejected for now, because ACO needs only
reading, and a reader without any write function is easier to check. They would be worth a new look before real
equipment is connected.

### A new area `collection`
Order of the areas: `people` ← `graph` ← `signals` ← `collection` ← `incidents` ← `actions` ← `simulation` ←
`reviews`.

| Part | Content |
|---|---|
| Tables | Reads, checks and stores measuring point tables |
| Protocols | One file for each protocol, with two functions: build a question, read an answer |
| Collection point | Asks at each interval, converts raw values, keeps readings until ACO has them |

The analysis sees only `signals`, so a further protocol is one more file in `collection`.

### Measuring point tables
One file for each controller in `catalogue/points/`, with the resource of the controller, protocol, network address and
its points. Example of a point:

```json
{"resource": "mec:conveyor:cv-t3-001", "metric": "motor_current", "address": "input:2", "form": "uint16",
 "unit": "A", "scale": 0.1, "valid": [0, 60], "interval_s": 60}
```

- `load-points` checks all files and stores them together or not at all. Reading uses only stored tables, so the
  previous ones stay in use after a refusal. Who may load data may load tables.
- Refused are: unknown resource or metric, a unit that differs from the metric, an address or a resource metric used
  twice, an interval that differs from the metric, and any network address other than this computer.
- A value outside `valid` is stored with the quality "bad". If a point cannot be read, nothing is stored for it.

### Two ways to the same simulated equipment

| Use | Way |
|---|---|
| `run` | Questions and answers are the same bytes as on the network, but handed over inside the program, at simulated time |
| `equipment` and `collect` | Two separate programs on one computer, connected over the network, in real time |

`equipment` goes on when `collect` or any other part of ACO ends. This shows that equipment does not depend on ACO.

### Read-only in three places
1. The protocols contain no function that builds a write request.
2. Before anything is sent, the connection checks the function number. Anything but reading is refused and recorded,
   with time, controller and request.
3. The simulated equipment refuses writes as well and counts them, so that tests can prove that none arrived.

### Lost connection
The collection point hands each reading to ACO directly. If that fails, the reading goes into the collection point's own
database file, because it must work without ACO, and stays there until ACO has stored it. Sending it twice is
harmless, because ACO stores one reading per point and time.

- After the connection returns, current readings are sent first, then the stored ones from old to new, 5,000 at a time.
- Trial: 72 hours of 60 points, read every minute, are 259,200 readings. They take 4 MB and are added in 2 seconds.
- A reading is late if it arrived more than 3 intervals after its time. This follows from the stored times, so no
  column is added.
- Alerts look only at readings that are not late. Late ones count for the history and for the trend.
- A new resource `it:collection-point:baggage-hall` stands for the collection point. If it is silent, there is one alert
  with everything behind it. If only a controller does not answer, the alert names that controller. Silence is
  judged by the metric with the shortest interval; otherwise a controller would be reported before the conveyors behind it.
- The collection point has criticality P1. With P2, its incident would be P3 and nobody would be told.

### Conveyor metrics

| Metric | Unit | Every | Limit | Wear shows as |
|---|---|---|---|---|
| `load` | bags/min | 60 s | None, shows demand | – |
| `speed` | m/s | 60 s | 80% of the rated speed, low | – |
| `motor_current` | A | 60 s | Rated current | 4% rise |
| `vibration` | mm/s | 300 s | 4.5 | 10% rise |
| `temperature` | °C | 300 s | 80 | 8% rise |

Limits and rises are provisional. They need the figures of the manufacturer before real use.

### Normal value for the present load
Today's normal range compares with the same time on the last 7 days. That does not fit wear. In the trial:

| Case, with 3 weeks each | Range by time of day | Range by load |
|---|---|---|
| Wear | Alert ends on day 4 while the wear goes on, because the range has moved with it | Alert stays |
| 50% more baggage within a week | 1 to 4 false incidents | None |

A metric with `wear` in its definition therefore gets another normal value: a straight line over the load, learned from
the first 7 days and then fixed. Judging begins after 3 days with readings. Times at which the equipment stands still do
not count. Metrics without `wear`, and so all IT metrics, keep today's range.

The line is stored with the period and the number of readings it was learned from. It stays valid after the readings
themselves have been removed.

### Rule for a slow decline
Once an hour, the last 4 days are compared with the normal value for their load. A decline is reported when, for one
metric:

1. the last 24 hours and the last 6 hours are beyond the rise in the table above, or beyond the usual scatter if that
   is greater,
2. the two days before are beyond half of it,
3. each of the last 3 days is worse than the one before, and
4. the rise over the last 2 days is at least half of it, and at least a quarter of it came in the last day.

The fourth condition excludes a single jump that then stays level. It was added during the build.

Other metrics of the same resource that are beyond half of their rise and worse than 3 days ago are named in the same
alert.

| Trial, 500 seeds each | Reported | Day of the report |
|---|---|---|
| Normal week | 0 | – |
| 50% more baggage within a week | 0 | – |
| Rise for one day | 0 | – |
| Steady wear | 500 | 2.5 to 3.7 |
| Wear that gets faster | 500 | 3.3 to 5.6 |

With only 3 days of learning, 1 of 300 one-day rises was reported wrongly.

### One incident for one decline
In the trial, vibration left its range on day 2 and motor current between day 3 and day 7, which gave two incidents.
Alerts are joined today only if they start within 5 minutes of each other. New rule: an alert of a resource whose `wear` metrics already
have an alert in an open incident joins that incident, whenever it starts. IT incidents stay as they are.

A decline alone has the kind of cause "declining". Priority follows today's rules. No runbook fits, so a work order for
an inspection is created.

### Condition value
For each `wear` metric: 1 at its normal value, 0 at its limit, in a straight line between, from the last 24 hours. The
lowest metric gives the value of the resource. `condition` shows every metric with its part.

Alternative: an average. Rejected, because a good temperature would hide a bad bearing.

The value is "unknown", with the reason, if a reading is missing, normal values are still being learned, or the
equipment stands still. The 4 conveyors of the standby line are therefore unknown, not good.

### Time left
- Earliest: the fastest rise of the last days, 1.5 times as fast and still getting faster as it did so far.
- Latest: the slowest rise of these days, at two thirds of its speed.
- Shown only while a decline is reported and at least 3 days of it are known, together with the number of days and
  readings.

Trial with 500 seeds, estimated twice a day: with steady wear the true time was always within the range. With wear that
gets faster it was within in 88% of the estimates, and otherwise the limit was reached sooner. The range is wide: for 4
days left it says about 2 to 7. ACO states that it is an estimate and that the limit may be reached sooner.

### New start after a replacement
`finish N --note TEXT --replaced PART` records the part with the work order. Learning starts again at this time, the
decline alert ends, and the old normal values stay stored with their period. Until 3 days are known, the condition is
"unknown, learning"; fixed limits still raise alerts.

### Longer runs
- A scenario can state `step_s`. Equipment scenarios use 60 instead of 5 seconds.
- Earlier values are created once for a run of several days, not once for each day.
- Vibration and temperature are read every 5 minutes. A week with 12 conveyors takes about 2 minutes and
  16 MB; the slowest simulated minute takes 1 second.

| New scenario | Expected result |
|---|---|
| `conveyor-week` | No incident |
| `conveyor-wear` | One incident with one decline alert naming vibration and motor current, before any limit |
| `conveyor-more-load` | No incident |
| `conveyor-one-day` | Vibration leaves its range, no decline |
| `conveyor-connection` | Connection lost for 2 hours: one alert, readings added late, no further alert |

### Results
Measured on 2026-12-13 with the built scenarios. All 20 seeds of each scenario gave the expected result.

| Check | Result |
|---|---|
| `conveyor-week`, `conveyor-more-load` | No alert; condition of the running conveyors 0.96 to 1 |
| `conveyor-wear` | Vibration leaves its range on day 1.3 to 2.1, decline reported on day 2.9 to 3.3, motor current leaves its range on day 2.6 to 5.4; one incident P2, score 0.80, condition 0.38 to 0.42 at the end |
| `conveyor-one-day` | One alert of vibration, one incident P2 with unknown cause, no decline |
| `conveyor-connection` | One alert and one incident P2 for the collection point |
| IT scenarios, 20 seeds each | As expected, without a difference between the seeds |
| Full load (288 resources, 1,540 metrics, 60 simulated minutes) | Slowest step 0.71 s of the 5 s available |
| Database of the version before this change | Incidents, actions, work orders, reviews and messages kept |

### Older databases
`collection` gets its own tables. `incidents` gets a table for normal values and the alert kind "declining"; `actions`
gets a column for the replaced part. Existing records are kept.

## Risks / Trade-offs

- [ACO's own protocols may not match every device] → Tests use the examples from the published standards as well as
  ACO's own simulation. Real equipment is out of scope.
- [Wear that began before the learning period counts as normal] → The fixed limits still hold. A later change could
  compare conveyors of the same model.
- [Wear that levels off is reported too] → It is worse than normal, so an inspection is right. The time left then grows.
- [Slower wear than in the trial is reported later] → It is reported once it is clearly visible on three days in a row.
- [A run of a week takes minutes] → The command shows the simulated day it has reached.
