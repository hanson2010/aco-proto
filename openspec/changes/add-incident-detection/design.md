# Design

## Context

The resource graph and the sample airport exist. This change adds simulated faults, the data they
produce, and the analysis that turns alerts into one incident with a likely cause. All data is simulated.
Actions, work orders, priorities and notifications follow in later changes.

Figures marked "trial" were measured on 2026-12-12 on the development machine with the sample airport.

Results of the built version, measured on the same day:

- Both scenarios gave the expected result with 20 further seeds each.
- Sped up, one hour with 287 resources and 1,535 points stored all 686,015 readings. The slowest step took
  0.65 of the 5 seconds available. The only incident was the configuration fault.
- In real time, the same hour also stored all 686,015 readings with none rejected. The slowest step took 0.66
  seconds, and the only incident was again the configuration fault.

## Goals / Non-Goals

**Goals:**
- The same scenario always gives the same incident, so that versions can be compared.
- Every ranking can be explained from stored records.
- A new scenario, fault or metric needs only files.

**Non-Goals:**
- LLM, learned trends, slow declines, equipment protocols, screens.
- Connections to real data sources. They would use the same intake later.

## Decisions

### Three new areas

| Area | Content | May use |
|---|---|---|
| `signals` | Intake, quarantine, readings, logs, traces, changes, retention | `graph` |
| `incidents` | Normal ranges, alerts, grouping, causes, similar incidents | `graph`, `signals` |
| `simulation` | Clock, faults, scenarios, scoring | `graph`, `signals`, `incidents` |

The order is one-way and added to the import test. `incidents` therefore cannot reach the expected answer
of a scenario, which belongs to `simulation`. Simulated data passes through the same intake as any other.

### ACO groups alerts itself
Keep is not used. By its documentation it groups by services and dependencies, without equipment, power or
locations, and ACO needs its own graph for the causes anyway. Keep was not run. It can still be considered
for notifications.

### One clock for each run
A run has its own clock, start time, seed and number. The simulation moves the clock in steps of 5 seconds;
each step supplies data and then calls the analysis with the present time. A ten-minute fault finishes in
seconds. `--real-time` waits between the steps. The number of the run is stored with every record, so runs
never mix. Each measuring point has its own random generator, made from the seed and its name, so a further
point does not change the others.

### Metrics are described in files
`catalogue/metrics/<resource type>.json` lists the metrics of a type:

```json
{
  "connections_used": {
    "name": {"en": "connections in use", "zh-CN": "已用连接数"},
    "unit": "count", "interval_s": 15, "abnormal": "high",
    "limit": {"field": "max_connections", "share": 0.9},
    "smallest_change": 10
  }
}
```

- `abnormal` is `high`, `low` or `both`.
- `limit` is a number or a share of a field of the resource, such as its largest number of connections.
- `"shows": "state"` marks metrics that say whether a resource works.
- `smallest_change` stops alerts for tiny changes of a metric that is almost constant.
- `"shows": "demand"` marks metrics such as requests per second. High demand is a reason, not a symptom.

A source states which resources it covers. Those resources are expected to send all metrics of their type,
unless they are planned or retired.

### Intake
All data arrives as events with a kind, an identifier, a source, a resource and a time. An event that fails
a check goes to quarantine with the reason as a key and the original content. Checks: known resource, known
metric, unit, quality, time zone, and time at most 60 seconds after the present. Late data is accepted, but raises no alert.
A reading is identified by its point and time, every other event by its source and identifier.

A source can also report that it cannot be read. A query for logs, traces or changes therefore always
returns its state (`failed`, `empty` or `found`), sources and time window, never only a list. A kind of data that
no source covers counts as `failed`.

Log texts are data of the monitored systems. They are shown as they arrived and not translated.

### SQLite for readings
The full load is 750 IT points every 15 seconds, 700 equipment points every 5 and 50 energy points every 60.
Trial: one hour is 687,000 rows, took 41 seconds to write, and the slowest of 720 batches took 0.2 seconds.
A row needs 22 bytes, so 30 days at full load need about 11 GB. That is acceptable for a prototype whose runs
are short. Averages for old readings are added when a run really gets that long.

### Retention with kept evidence
Data older than its period is removed at the end of each run and by a command. Age is measured by the clock
of the run. `incidents` marks records that serve as evidence through the service of `signals`, and marked
records stay. `signals` does not need to know what an incident is.

### Airport time as a fixed offset
`catalogue/settings.json` gets `"utc_offset": "+08:00"`. Named time zones such as `Asia/Shanghai` would need
the package `tzdata` on Windows. China has no summer time, so an offset is enough. All commands, including
those of `add-resource-graph`, show times with this offset.

### Normal range from the same time of day
The range is the median of earlier values ± 4 × the scaled median absolute deviation, and at least
`smallest_change` wide. Earlier values are those of the last 7 days within 30 minutes of the same time of
day, so a daily rise is normal. At least 3 days and 30 values are needed. Otherwise the fixed limit is used
and the alert says so. Mean and standard deviation were rejected, because one earlier fault would widen them.

A scenario supplies one value every 5 minutes of the last 7 days for the points it uses, only for the times of
day that the run needs.

### Alerts
An alert starts when a metric is outside its range for 45 seconds and at least 2 readings in a row. It ends
after 45 seconds back inside. Trial: no false alert in 60 simulated days of a point with a daily pattern and
random noise. Real data has patterns that this noise does not, so this only shows that the method is sound.

| Kind | Raised when |
|---|---|
| `out_of_range` | A metric leaves its normal range |
| `over_limit` | A metric without enough history passes its fixed limit |
| `missing` | A resource or one of its metrics is silent for three intervals |
| `received` | Another system sends an alert |

When all metrics of a resource are silent, one alert is raised for the resource. The state of a resource is
`normal`, `abnormal` or `unknown`; a silent resource is `unknown`. Readings of bad quality count as missing.
The same kind of alert on the same metric of a resource in an open incident increases its count.

Demand metrics raise no alert. They are kept as evidence.

### Grouping
A new alert joins an open incident when it starts within 5 minutes of the incident's latest new alert and
its resource is connected to an alerting resource of the incident in one of two ways:

1. One can affect the other through any failure path.
2. Both have a direct cause in common, one step away, not counting locations.

The second rule is limited on purpose. Trial: without a limit, 99% of all pairs of resources in the sample
airport share some cause, such as the terminal or the incoming power, and everything would become one
incident. With one step it is 4%, with two steps 11%. If the common cause itself raises an alert, the first
rule connects everything behind it at any distance.

If an alert connects two open incidents, the later one is merged into the earlier one and keeps a reference.

### Causes
Candidates are the alerting resources and every resource with a failure path to at least two of them. A
candidate whose readings are all normal is removed. Each remaining candidate gets a score:

| Part | Points | Given when |
|---|---|---|
| Explains others | 0.35 | Multiplied by the share of the alerting resources, except itself, it has a failure path to |
| Is abnormal itself | 0.25 | It has an alert |
| Was first | 0.20 | Its first abnormal or missing reading is at most 15 seconds after the first in the incident |
| Logs | 0.10 | It has warnings or errors in the window |
| Traces | 0.10 | Requests spend most of their extra time in it |

A part without data gives no points and is listed as missing, so a failed query can never raise a score.
Each part counts once, however many records support it. Of equal scores, the candidate closer to the alerts
comes first, then the one that could affect fewer resources: a rack is a more likely common cause than the
whole room.

Trial, with assumed alerts and the real sample graph:

| Fault | First | Second |
|---|---|---|
| Configuration fault | Database 1.00 | Flight search 0.44 |
| The same, logs unreadable | Database 0.90 | Flight search 0.34 |
| Load peak | Flight information core 1.00 | Gateway 0.25 |
| Stalled feed (later change) | Message service 0.80 | Flight information core 0.62 |
| Pier switch (later change) | Distribution switch 0.90 | Access switch 0.52 |
| One abnormal metric, no logs or traces | Gateway 0.45, shown as unknown | – |

### Confidence
The confidence is the score of the first candidate, reduced by the amount by which its lead over the second
falls short of 0.15.

| Confidence | Result |
|---|---|
| Below 0.50 | The cause is unknown. The incident lists what is known, what is missing and the next check |
| 0.50 to 0.85 | A person has to confirm the cause |
| 0.85 and more | The cause is shown as likely |

The next check names the most useful missing part: first logs or traces that could not be read, then the
unmeasured resource that would explain the most alerts. The output calls the value a score and never a
probability, because a few scenarios cannot calibrate it.

### Trigger
A change on the first candidate, or on a resource with a failure path to it, is the possible trigger when it
lies in the 60 minutes before the first abnormal reading. It gives no points. Otherwise a harmless change
would raise the confidence in a wrong cause. The incident states one of three results: the change, "none
recorded" with the sources that were checked, or "not known" when a source could not be read.

### Kind of cause
Each cause has a kind: `degraded`, `overloaded`, `failed`, `silent` or `not_measured`. `overloaded` needs a demand metric
above its normal range on the cause or on a resource that depends on it. `failed` needs a record that says
so, such as a state reading. Without one, a silent resource is only `silent`.

### Windows and repeated analysis
The window starts 60 minutes before the first abnormal reading. The causes are ranked again when an alert
joins, and a last time 5 minutes after the incident opened; then the window closes. Each analysis is stored with its
window, the normal ranges it used, its parts and its evidence. Analysing a stored window again uses only
records that had arrived by its end, so it gives the same result. Later alerts join the incident without
changing its causes.

A person can confirm any candidate, or name another resource. The computed ranking stays visible.

### Similar incidents
Only closed incidents with a confirmed or likely cause are compared, from all runs. Two incidents are similar
when their causes have the same resource type and kind, and at least half of their alerts match by resource
type and metric. The result names what matches. It refers to the earlier incident without using its data, and
never changes the ranking. Until `add-governed-recovery` exists, the recovery action is shown as not recorded.

A person closes an incident after its alerts have ended.

### Faults and scenarios are files

| File | Content |
|---|---|
| `catalogue/faults/<name>.json` | Effects on the metrics, logs and traces of the target, and on dependents by resource type, with a delay |
| `catalogue/scenarios/<name>.json` | Names, start time, length, resources that send data, faults with target, strength, start, duration and spread, changes, received alerts, silent resources, sources that cannot be read, expected answer |
| `catalogue/usual.json` | Usual value, daily pattern and noise of each simulated metric |

The expected answer holds the number of incidents, the first-ranked cause, the trigger and statements that
are not allowed, each as a resource with a kind of cause or a state. It is read only after the run has ended.

**Configuration fault:** the idle timeout of `it:database:fids-01` is switched off, so connections are never
released and run out. The 12 alerts are:

| Resource | Metrics | Alerts |
|---|---|---|
| Database | Connections in use, refused connections | 2 |
| Core, search and layout services | Response time, share of errors | 6 |
| Gateway | Response time, share of errors, waiting requests, completed requests | 4 |

The gateway has the most alerts on purpose. Display control goes on showing the last data and raises none.

**Load peak:** more requests reach the gateway and the core service runs out of processor capacity. The
expected cause is the core service with the kind `overloaded`, without a trigger.

### Tables

| Area | Tables |
|---|---|
| `signals` | `signals_run`, `signals_point`, `signals_reading`, `signals_event` (logs, traces, changes, received alerts), `signals_source`, `signals_outage`, `signals_quarantine`, `signals_kept` |
| `incidents` | `incidents_alert`, `incidents_incident`, `incidents_analysis`, `incidents_evidence` |
| `simulation` | `simulation_run` with scenario, seed, state and score |

### Commands

| Command | Purpose |
|---|---|
| `scenarios`, `run NAME [--seed N] [--real-time]` | List and run scenarios; a run ends with its score |
| `runs` | List runs |
| `receive FILE` | Take events from a file into a run; they are stored, not analysed |
| `evidence ID` | Readings, logs, traces and changes of one resource in a time window |
| `quarantine` | Rejected data with reason and source |
| `incidents`, `incident NUMBER` | List incidents; show one with causes, evidence and similar incidents |
| `confirm-cause NUMBER RESOURCE --by NAME`, `close NUMBER --by NAME` | Decisions of a person |
| `expire` | Remove data older than its retention period |

Commands that read data use the latest run unless `--run` names another. Limits and periods in this document
are the defaults in `catalogue/analysis.json` and apply to all scenarios.

## Risks / Trade-offs

- [Simulated faults spread along the same graph that the analysis uses] → A good score shows that the method
  works if the graph is right, not how it performs at a real airport. One test removes a relation from the
  graph of the analysis only, and expects a lower confidence or an unknown cause.
- [The points of the score fit the known scenarios] → All scenarios use the same settings, and each new fault
  adds a scenario. The points are not adjusted for a single one.
- [Two unrelated faults on connected resources within 5 minutes become one incident] → The second cause still
  appears among the candidates. A person can name another cause.
- [Effects that take longer than 5 minutes, such as warming rooms, open a second incident] → The equipment
  changes review this limit.
- [A program that stops during a run loses its counts of readings in a row] → The run is marked as stopped and
  is repeated.
