# Design

## Context

Any typed name can approve an action today, every incident looks equally urgent, and nobody is told about one.
This change adds people with roles, priorities, notifications, availability targets and the risk of actions.
It changes every area, because each decision now needs a right.

Flight data follows in `add-flight-context`, screens in `add-operator-views`. Until then the scenarios state
the flight load, and notifications are messages that a person reads with a command.

Figures marked "trial" were measured on 2026-12-13 with a throwaway script, the sample airport and both
scenarios with 20 seeds each.

## Goals / Non-Goals

**Goals:**
- Every decision has a person with the right to make it, and every refusal is recorded.
- One incident means one message for each person, unless it becomes more urgent or nobody takes it.
- Every priority and risk can be explained from its values.
- A later web interface uses the same checks.

**Non-Goals:**
- Passwords, encryption, real messages by email or chat, duty rosters.
- Restricted documents. They come with `add-assisted-analysis`.
- Affected flights and passengers. The airport view says that they are not known yet.

## Decisions

### One new area at the base

`people` ← `graph` ← `signals` ← `incidents` ← `actions` ← `simulation` ← `reviews`

| Area | New content |
|---|---|
| `people` | People, roles, rights, choices, messages, recorded refusals |
| `signals` | Flight load of a run; the collection point of a source |
| `incidents` | Priority, availability, maintenance, repeated and unstable alerts, when to notify |
| `actions` | Risk, approvals by admins, requests, reported problems |

`people` comes first because every other area asks it for rights. It knows nothing about resources, so
`incidents` checks the services and systems of a choice before `people` stores it.

### People without passwords
`python -m aco me Li` stores the name on this computer; every command then runs as Li. `--by NAME` uses another
name for one command. ACO trusts the name. This is enough to show the rules on one computer, but not for use on
a network.

- While the database has no people, only `person NAME --role admin` works.
- Rights are checked in two places. `aco/__main__.py` refuses a person without a role before any command, except
  `--help`, `lang` and `me`. Each `service.py` checks the right for a decision before it changes anything.
- A removed person keeps their name in old records. The last admin cannot be removed or given another role.
- Language, view and choices belong to the person, no longer to the computer.

| Right | viewer | user | admin |
|---|---|---|---|
| See everything, change own language, view and choices | yes | yes | yes |
| Load, confirm and decide about resource data; run, continue, receive; maintenance | – | yes | yes |
| Take incidents, confirm causes, close; request actions; work orders; reports; follow-up work | – | yes | yes |
| Approve and reject actions, mode, clear a block, accept and decline preventive records | – | – | yes |
| People and roles, expire old data | – | – | yes |

Alternative: checks only in the commands. Rejected, because the web interface would need them a second time.

### Priority
The *level* of a service is its criticality. For each airport service that the alerting resources can affect:

| State of the service | Meaning | Priority |
|---|---|---|
| Failing | Its last two measurements are over the limit (see Availability) | Level of the service |
| At risk | Not failing, or not measured | One below the level of the service, and never above that of the most critical alerting resource |

The most urgent service decides. If there is none, the priority is one below the level of the most critical
alerting resource. Then three rules can raise it:

- The allowance of an affected service is used up or will not last: one higher.
- A safety-critical resource raised an alert: at least P1.
- The incident is marked as urgent after a failed undo: P0.

The priority is calculated in every step but only rises while the incident is open, so it does not change back
and forth. `incident` shows the services, their state and every rule that applied.

Expected from the sample airport: configuration fault P0 (displays failing), load peak P1 (slower, but within
the limit), one conveyor P1, one flight display P2, test server P3.

### Availability
`catalogue/targets.json` lists the measured services. Each has its `measured_by` resources and can have its own
target and period; the defaults are 99.95% and 30 days.

| Service | Measured by |
|---|---|
| Flight displays (east, west, halls) | Flight information gateway, display control |
| Flight information on the website | Flight information gateway |
| Passenger announcements | Announcement service, which gets a response limit in the sample airport |

- A reading is over the limit if the response time exceeds `response_limit_ms` or the share of errors exceeds 5%.
- A minute is unavailable if this is true for at least half of the readings of any measuring resource. It is
  unknown if such a resource sent none. It is judged one minute later, so that late readings count.
- Trial: the configuration fault without action costs 10 minutes of the displays with every seed, the load peak
  none.
- Periods of 30 days follow each other from a configured date. A sliding period has no end before which the
  allowance could run out.
- The use per day is the minutes used divided by the days since the period began, at least one. If this uses up
  the allowance before the period ends, the service gets a warning with the date.
- Minutes during maintenance count too, because passengers notice them.
- `services` lists target, used, unknown and remaining minutes. Used minutes name the incidents that were open
  for the service at that time.

A run lasts minutes, a period 30 days. A scenario can therefore state the minutes used before it began, as
`used_before`. Without it, they are 0. The output marks them as simulated.

A service can instead have a `share`: two metrics, good and all, such as bags sorted correctly and bags in
total. The sample airport gets its first one with `add-equipment-monitoring`; here the tests use one.

### Repeated, unstable and grouped alerts

| Case | Rule |
|---|---|
| Returns while the incident is open | Counted on the same alert (already built) |
| Returns within 30 minutes after the incident was closed | The incident is opened again, with the same number and causes |
| Returns later | New incident that names the earlier one |
| 10 crossings of the normal range within 10 minutes | One alert, marked as unstable until 10 minutes pass without a crossing |
| All resources of one source are silent | One alert for its collection point; the resources are shown as unknown |
| A silent resource lies behind another silent one | One alert for the first one; the others are shown as unknown |

- Short crossings raise no alert today, because an alert needs 45 seconds out of range. The unstable rule counts
  them. Trial: without a fault near the limit there were at most 3 crossings in 10 minutes.
- A source can name its collection point with `point`, a resource such as a controller.
- A reopened incident keeps its records. An action that was already tried is not proposed again; a work order is
  created. Its review is shown as open until the incident is closed again.

### Maintenance
`maintenance RESOURCE … --from TIME --until TIME --note TEXT` announces work on the named resources only. Their
alerts are stored without an incident and without a message. A resource that is not named is treated as usual,
even if it depends on a named one, so a planned task cannot hide an unplanned effect. An alert that is still
active at the end opens an incident. `maintenance --end N` ends it early. An incident that such work may have caused
names the maintenance.

### Who is notified, and when

| Event | Who | When |
|---|---|---|
| New incident | Everyone whose choice fits; all admins if nobody chose a P0 or P1 | P0 at once, others after 60 seconds |
| Higher priority | The same, by the new priority | At once |
| Safety-critical resource for the first time | The same | At once |
| Opened again | The same | At once |
| Not taken in time | All admins | After 5 minutes for P0, 15 for P1, 60 for P2, never for P3 |
| Allowance will not last, or is used up, and no incident is open for the service | Everyone whose choice fits | Once for each period, with all services in one message |

- The 60 seconds let an incident grow before anybody reads it. Trial: the displays fail 15 seconds after the
  incident opens with every seed, so each person gets one message, with P0.
- While an incident is open for a service, its allowance is part of that incident and no message of its own.
- Each message names the incident, the priority, the affected services and why it was sent.
- `take N` accepts an incident. Confirming a cause or deciding about an action also counts as taking it.
- The times are those of the clock of the run, in `catalogue/priorities.json`.
- A message is stored as text key and values with the language of the person, like all texts of ACO.
- Choices: priorities, airport services, and systems, where a system is a domain, a type or one resource.
  Empty means all. Users and admins start with P0 to P2, viewers with none.

Keep is not used. Its trial is on hold, and it would need its own server for something that is a table here. A
real channel can later be added where messages are stored.

### Figures about noise
`noise [--run N]` and `incident` show four numbers: alerts received (every return counted, and every silent
resource), alerts after combining, incidents, and messages. Escalations are counted separately. Every combined
or suppressed alert keeps its reason: returned, unstable, behind another resource, or maintenance.

### Records of an incident
A new table only grows and holds what happened to an incident: opened, priority changed, taken, escalated,
action proposed and verified, problem reported, closed, opened again. It supplies the progress in the airport
view and the timeline of the review.

### Views
`incident N --view airport|technical`; each person has a usual view, at first `technical`.

| View | Shows |
|---|---|
| Airport | Priority with its reason, affected services with state and minutes, reported problems, progress |
| Technical | What `incident` shows today, with priority and actions |

### Flight load
A scenario lists periods with `low`, `normal` or `peak`. `signals` answers two questions: the load at a time, and
the next time with a lower load. `add-flight-context` later answers them from the flight plan. Without an entry
the load is unknown and treated as peak. The configuration fault gets `normal`, the load peak `peak`.

### Risk of an action
A runbook states with `interrupts` whether its step can interrupt the services behind its targets. Both the
rollback and the restart do. Services that are already failing do not count, because they cannot be interrupted
further. The most critical remaining service gives the base:

| Service that may be interrupted | Low load | Normal | Peak or unknown |
|---|---|---|---|
| None, P3 | low | low | low |
| P2 | low | low | medium |
| P1 | low | medium | medium |
| P0 | medium | medium | high |

The base rises by one step if at least two of these are true: a target is P0, there is no undo step, the score is
below 0.95 and nobody confirmed the cause. A failed rehearsal stops an action before its risk matters.

| Risk | T1 | T2 | T3 |
|---|---|---|---|
| Low | Runs | One admin | Advice |
| Medium | One admin | One admin | Advice |
| High | Two admins | Two admins | Advice |

In the configuration fault the displays are already failing. The announcements (P1) still work, so the rollback
has medium risk and needs one admin. If it were proposed while the displays still work during a peak, it would be
high.

### Approval and execution
- The first of two approvals gives the new state `approved_once`. The same admin is refused the second time.
- If fewer admins exist than needed, the proposal says so. Without the second approval it becomes a work order
  when the run ends, as today.
- The risk is evaluated again as an eleventh check directly before execution. If it has risen and more or new
  approvals are needed, all earlier approvals end and the run waits again. If it has fallen, nothing changes
  for an approved action. A T1 action that waits runs by itself as soon as its risk is low, for example because a
  person confirmed the cause or the peak is over.
- Next to the risk the proposal shows what waiting means: the services that are failing, the minutes left of
  their allowance, and that these continue to fall. If none is failing and a later load would lower the risk, it
  names that time. An admin can approve in both cases.
- `request INCIDENT RUNBOOK` lets a user ask for a runbook that fits the cause but was not chosen. It is proposed
  in the next step of the run and passes the same checks. One that does not fit or was already tried is refused.

### Reported problems
`report SERVICE --text TEXT` adds the report to the most urgent open incident of the latest run that affects the
service. Otherwise `actions` creates a work order for it, without an incident, with the due time of its criticality.

### Tables and older databases

| Area | New |
|---|---|
| `people` | `people_person` with language, view and choice; `people_message`, `people_refusal` |
| `signals` | `signals_flight_load`; collection point of a source |
| `incidents` | `incidents_event`, `incidents_maintenance`, `incidents_availability`; fields for priority, taken, earlier incident, unstable, silent resources behind an alert, maintenance |
| `actions` | `actions_request`, `actions_finished` (runs that have ended); risk of each step; a work order can be without an incident |

Older databases are brought up to date when they are opened. Their names stay as text, and nobody gets a role
from an old record. The first admin is entered once. Incidents from before this change have no priority.

### Commands

| Command | Purpose |
|---|---|
| `me [NAME]` | Show or choose who is working at this computer |
| `people`, `person NAME --role ROLE`, `person NAME --remove` | List, add, change and remove people |
| `refusals` | List refused requests |
| `choices [--priority P0,P1] [--service ID] [--system NAME] [--view VIEW] [--reset]` | Own notifications and view |
| `messages [--all]` | Own unread messages, or all of them |
| `take N` | Accept an incident |
| `services [--run N]` | Availability of the measured services |
| `noise [--run N]` | Alerts, incidents and messages |
| `maintenance [RESOURCE … --from --until --note] [--end N]` | List, announce and end maintenance |
| `request INCIDENT RUNBOOK` | Ask for an action |
| `report SERVICE --text TEXT` | Report a problem |

`--by` becomes optional in every command that has it today. `incidents` is ordered by priority.

## Risks / Trade-offs

- [Anybody can work under another name] → Accepted for the prototype on one computer. Real sign-in is needed before
  the web interface is offered on a network.
- [Nothing works before the first admin is entered] → The refusal names the command, and the README starts with it.
- [Priority and risk are rules of thumb] → Their values are in tables and files, each result shows its reasons, and
  the tests fix the expected result of every scenario.
- [A priority never falls while an incident is open] → An incident can look more urgent than it still is. The state
  of its services is shown next to it.
- [An escalation is certain if a run is not stopped, because nobody can take the incident meanwhile] → Escalations
  are counted separately. In advice-only mode this will show up in every longer run.
- [Unknown load is treated as a peak] → More approvals than needed until `add-flight-context`, never fewer.
- [Every service and test needs people now] → The tests get one admin, one user and one viewer in `support.py`.
- [Analysis steps become slower] → Availability is calculated once a minute for a few services. The full load is
  measured again (see Results).

## Results

Measured on 2026-12-13 with the sample airport:

| Check | Result |
|---|---|
| Both scenarios, 20 seeds each, advice only | Right cause, P0 and P1 with every seed; 10 and 0 unavailable minutes; no unstable alert |
| Configuration fault, 20 seeds, approved by one admin | Recovery verified with every seed; 2 unavailable minutes; 12 alerts, 1 incident, 1 message for each of 3 people, no escalation |
| Full load (287 resources, 1,535 metrics, 25 simulated minutes) | Slowest step 0.60 s of the 5 s available |
| Database of the version before this change | Incidents, actions, work orders and reviews kept; a waiting run goes on; nobody has a role |
