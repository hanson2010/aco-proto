# ACO – Airport Cognitive Operations

A prototype that describes the IT components and the MEC (electromechanical) equipment of an airport, shows how a failure spreads
between them, finds the likely cause of simulated faults, undoes them after approval, finds conveyors and
escalators that wear, warns before a terminal area becomes crowded or a power circuit reaches its limit, and proposes settings that save cooling energy. It comes with a fictional airport. All data, equipment and actions are simulated.

| Term | Meaning |
|---|---|
| Resource | Everything that ACO describes: IT components, MEC equipment, locations and airport services. A CMDB calls it a configuration item (CI) |
| IT component | Hardware and software, such as servers, switches, displays, databases and applications |
| MEC equipment | Electromechanical equipment, such as conveyors, escalators, chillers, UPS and airfield lighting, with its controllers |

## Install

Python 3.14 is needed, no other packages. Run every command in this folder.

## Start

Enter the first admin and tell ACO who you are. Then add a second admin and a user:

```
python -m aco person Li --role admin
python -m aco me Li
python -m aco person Wang --role admin
python -m aco person Zhao --role user
```

| Role | May do |
|---|---|
| `viewer` | See everything and change their own settings |
| `user` | Also load data, run scenarios, work on incidents, and close work orders |
| `admin` | Also approve and reject actions, change the mode, accept preventive records, remove old data, and give roles |

People without a role can use only `--help`, `lang` and `me`. `--by NAME` carries out one command as another
person. ACO does not check passwords: everybody who can start it can use every name.

Load the sample airport, then ask what a failed database affects and what can stop a chiller:

```
python -m aco load catalogue/airport --source airport
python -m aco impact it:database:fids-01
python -m aco causes mec:chiller:ch-1
```

## Web interface

```
python -m aco serve
```

Open http://127.0.0.1:8080 in a browser on this computer; other computers cannot open it. `--port N` uses another port. Ctrl+C
stops ACO and ends an active run. Choose your name at the top right: there are no passwords here either.

| Page | Content |
|---|---|
| Overview | What needs attention now, open incidents, limits, all resources and the flights |
| Incidents | For each incident: how the failure spreads, evidence, timeline, actions to approve, work orders and notes |
| Services | Availability, minutes left and flights |
| Equipment | Condition and wear, load against limits, cooling, fire alarms, inspections and maintenance |
| Reviews | Reviews, preventive records, figures, comparisons and drafts of the LLM |
| Simulation | Start, continue or end a run, change its speed, and let ACO act or only advise |
| Settings | Your view and messages; people and roles for admins |

Choose the speed "As fast as possible" for scenarios that simulate a week. One run at a time can be active on the pages. Export
saves a review, figures, a comparison or a draft as one HTML file, which a browser can print or save as PDF.

Loading and confirming data, `learn` and `measure` are possible only with commands.

## Commands

Find and show resources:

```
python -m aco find --domain MEC --location apt:area:east-pier --criticality P0
python -m aco show mec:conveyor:cv-t3-012
python -m aco history mec:conveyor:cv-t3-012
```

Confirm uncertain entries. Until then, `impact` and `causes` do not use them:

```
python -m aco pending
python -m aco confirm mec:generator:gen-1 POWERS mec:circuit:it-a
```

Load a second source and decide where it disagrees. Until then, the value of the first source counts:

```
python -m aco load catalogue/second-source --source bhs-export --by Wang
python -m aco conflicts
python -m aco decide 1 --use current
```

List entries that were not confirmed within the last 180 days:

```
python -m aco stale
```

Run a simulated fault, then look at the incident it caused, with its possible causes and evidence:

```
python -m aco scenarios
python -m aco run configuration-fault
python -m aco incidents
python -m aco incident 1
python -m aco evidence it:database:fids-01 --since 2026-12-12T08:09 --until 2026-12-12T08:12
```

An incident has a priority from P0 (most urgent) to P3, with its reasons. `--view airport` shows what it means
for the airport instead of the technical details. Read your messages, take charge of the incident, see the
downtime that each service has left, and report a problem:

```
python -m aco messages
python -m aco take 1 --by Zhao
python -m aco incident 1 --view airport
python -m aco services
python -m aco report apt:service:passenger-wifi --text "No connection at gate 12" --by Zhao
```

The airport view also lists the flights that the incident affects or could affect, with their estimated passengers. See
the flight plan of the run, and find a time at which no flight needs a resource:

```
python -m aco flights
python -m aco flights SMP1032
python -m aco quiet mec:baggage-belt:01 --minutes 90
```

Flight data that is older than 15 minutes is marked, and the flight load then counts as unknown.

Admins and users receive messages about P0, P1 and P2. If nobody takes charge within 5, 15 or 60 simulated
minutes, all admins are told. To receive fewer messages, and to see the airport view at first:

```
python -m aco choices --priority P0,P1 --service apt:service:flight-displays-east --view airport
python -m aco choices --reset
```

Announce maintenance. Alerts of these resources are then recorded, but open no incident until it ends:

```
python -m aco maintenance it:host:a-02 --from 2026-12-12T08:00 --until 2026-12-12T10:00 --note "New disk"
python -m aco maintenance --end 1
```

Record the cause you confirmed and close the incident. Later incidents then refer to it if they are similar:

```
python -m aco confirm-cause 1 it:database:fids-01
python -m aco close 1 --note "Setting restored by hand"
```

At first ACO only gives advice: it creates work orders with the steps that people should take. List and close
them:

```
python -m aco work-orders --run 1
python -m aco finish 1 --note "Setting restored" --by Wang
```

Let ACO act in the simulation. A run then stops its clock when an action needs your decision. Look at the
action, approve it, and let the run go on:

```
python -m aco mode act
python -m aco run configuration-fault
python -m aco action 2
python -m aco approve 2
python -m aco continue
```

ACO tries each action on a copy of the simulation first, and checks the result afterwards. If the service
recovers, the incident is closed. If not, the action is undone and a work order is created. If the action only
changes to a standby, a work order for the repair stays open.

A fire alarm stops all this: ACO withdraws and starts no action in the area, see below.

Read the review of a closed incident and decide about the preventive records it proposes:

```
python -m aco review 2
python -m aco accept 3 --owner Wang --due 2026-12-31
python -m aco decline 1 --reason "Already checked every month"
python -m aco follow-ups
python -m aco follow-up 1 --done --by Wang
```

Read the conveyors, sorters and escalators through their measuring points and find wear. This scenario simulates a
week:

```
python -m aco load-points
python -m aco points
python -m aco load-failures
python -m aco run conveyor-wear
python -m aco condition
python -m aco condition mec:conveyor:cv-t3-003
python -m aco incident 3 --view technical
```

The condition is 1 at the normal value for the present load and 0 at the limit; the worst metric counts. The time
until the limit is reached is an estimate. ACO advises to keep watching, to inspect or to repair, and names a quiet
time for the repair.

In `mode act`, ACO proposes to change a worn conveyor's line to the standby line. The action shows the sorting exits
that lose this line and the estimated number of delayed bags. Confirm the cause, approve, and let the run go on:

```
python -m aco action 3
python -m aco confirm-cause 3 mec:conveyor:cv-t3-003
python -m aco approve 3
python -m aco continue
```

The old line stops only after the standby line runs. If the standby line is in use, not on standby, or has an alert,
ACO proposes no change. The work order then names the reason and a quiet time for the repair: without flights if
possible, otherwise with low flight load.

An admin can let ACO learn to warn of conveyor wear earlier. `learn` simulates many conveyors, compares the result with
the usual rule and stores it as a version. `learned` lists the versions; only one that is better than the rule can be used:

```
python -m aco learn
python -m aco learned
python -m aco learned --use 1
```

If only the learned version warns, ACO asks for an inspection and proposes no action until a person confirms the cause.
The warnings of the rule are always shown. `learned --stop` stops its use.

For safety-critical MEC equipment ACO only gives advice: power, airfield lighting, boarding bridges, fire alarms, escalators
and lifts. If a safety limit is exceeded, the incident becomes P0 at once, all admins are told, and a work order says what
people have to do or decide. `incident` also shows what runs on a UPS and for how many minutes. Try a voltage dip:

```
python -m aco run voltage-dip
python -m aco incident 4
python -m aco work-orders
```

With a fire alarm, ACO withdraws waiting actions in the area, starts no new ones and undoes none; people receive work
orders. This lasts until an admin says that the alarm is over, also after the signal has ended. If a fire alarm panel sends
no data, actions in its area need two different admins. In this scenario a UPS battery overheats before the alarm:

```
python -m aco run ups-battery-hot
python -m aco incident 6
python -m aco alarms
python -m aco alarm-over apt:room:server-room-a --note "Fire brigade has left"
```

The incident of a fire alarm lists what else was abnormal in the area as a possible cause, not a proven one.

See which airfield lighting inspections are due or missed, and record one. Admins and users are told about missed ones:

```
python -m aco run lighting-insulation
python -m aco inspections
python -m aco inspected mec:light-circuit:runway-edge --note "One lamp replaced"
```

The limits and the number of inspections per day are assumptions. Check them against the present standards.

If `load-failures` was run before the scenario, the incident names the failures that fit the readings, the best first,
with the evidence for and against each and what is missing. The work order shows the first one. Closing it then needs
`--found` with what was found on site, unless this was already recorded for the incident: a name from `failures`,
`other` for another fault or `none` for no fault. These findings influence the order of failures in later incidents,
which also show them for resources of the same model:

```
python -m aco failures
python -m aco failures drive-bearing-worn
python -m aco finish 4 --note "Bearing replaced" --found drive-bearing-worn --replaced bearing
```

`--replaced` records a replaced part. The normal values are then learned again, which takes 3 days with readings.

The failure descriptions of the sample are mostly assumptions; each one states its source.

See the number of people in each terminal area and the forecast for the next 30 minutes, which follows from the flight plan.
Before an area exceeds its limit, admins and users receive one message. `areas AREA` then shows the flights with the most
passengers there and possible measures; no incident is opened:

```
python -m aco run crowded-pier
python -m aco areas
python -m aco areas apt:area:east-pier
```

Without up-to-date flight data there is no forecast. The times that passengers spend in an area are assumptions. A count that
contains anything besides counter, metric, value, unit, time and quality is refused, and its content is not stored.

In `mode act`, ACO proposes every 60 simulated minutes a chilled water temperature that is expected to save at least 3% of
the energy of chillers and fans, or to bring an occupied area back into its comfort range. It is a T2
action, see the tables below. Without an approval it expires after 60 minutes and nothing changes:

```
python -m aco run cooling-day
python -m aco cooling
python -m aco actions
python -m aco approve 6
python -m aco continue
python -m aco cooling --results
```

ACO checks the areas for one hour after a change. If an occupied area leaves 22 to 26 °C, 40 to 65% humidity or 1,000 ppm
CO₂, the earlier setting is restored. The saving is an estimate; a saving smaller than the error of the calculation is
not claimed. In `mode advice`, `cooling` only shows what ACO would propose.

See the load of the circuits that supply the chillers, and the highest load expected within 60 minutes. Before it exceeds 95% of
the limit, admins and users receive one message, and `supplies` names the loads that can be reduced and possible measures.
Beyond the limit an incident is opened. `incidents` shows which overloads, crowded areas and circuits belong to the same
flight peak:

```
python -m aco run flight-peak
python -m aco supplies
python -m aco incidents
```

`flight-peak-change` hides a faulty change in the same peak: it gets its own incident and a proposal to undo it.

`chiller-wear` simulates a week in which a chiller needs more and more energy. `incident N --view technical` shows how
much of the additional energy comes from the chiller, the weather and the passengers.

Read the simulated MEC equipment over the network in real time. Run each command in its own window and stop it with
Ctrl+C. These readings are stored, not analysed:

```
python -m aco equipment conveyor-wear
python -m aco collect
```

ACO only reads: it refuses and records every other request to MEC equipment. `points` shows these refusals. Measuring
points can only use addresses of this computer. If ACO cannot be reached, `collect` keeps the readings of the last 72
hours and delivers them later.

See whether operations improve: times to detect and recover, alerts per incident, right causes, results of actions and
repeated faults, with three goals. `--show FIGURE` lists the incidents behind one figure. To compare with the time without
ACO, run the same scenario again without actions:

```
python -m aco run configuration-fault --without-actions
python -m aco figures
python -m aco figures --show recover
```

`figures 1-5 6-10` shows two ranges of runs side by side. `compare N N` compares two runs of the same scenario and
seed with different settings, for example one with `run NAME --limits fixed`, which uses only fixed limits. Such
comparison runs do not count in the figures.

For each approval at least 3 minutes are counted, because a run stands still while it waits. How long a fault lasts without
ACO is an assumption of the scenario. The figures do not prove results at a real airport.

A fault is repeated if an earlier incident had the same confirmed cause and the same failure. If a preventive record was
accepted before, `review` and `follow-ups` ask for a check: an admin keeps it with `accept N` or withdraws it with `decline N`.

List the runs, show rejected data, and remove data that is older than its retention period:

```
python -m aco runs
python -m aco quarantine
python -m aco expire
```

| Score of the first cause | Meaning |
|---|---|
| 0.85 and more | Likely cause |
| 0.50 to 0.84 | A person has to confirm the cause |
| Below 0.50 | Cause unknown; the incident names the next check |

The score is not a probability.

| Tier of an action | Meaning |
|---|---|
| T1 | Runs without approval if its risk is low; on MEC equipment it becomes T2 |
| T2 | Always needs approval |
| T3 | Advice only, always for safety-critical resources |

| Risk of an action | Approval of T1 | Approval of T2 |
|---|---|---|
| Low | None | One admin |
| Medium | One admin | One admin |
| High | Two different admins | Two different admins |

The risk follows from the services that the action can interrupt and the flight load. `action` shows each
reason. If the risk rises after the approval so that more approvals are needed, the action waits for new ones.
No action runs while its cause is neither likely nor confirmed.

- `run --seed N` changes the random values; the same number always gives the same data.
- `run --real-time` runs as fast as real time. Without it, a run takes seconds, and a simulated week some minutes.
- `--run N` shows data of an earlier run. Without it, the latest run is used.
- `continue --minutes N` stops the run again after N simulated minutes.
- `request N RUNBOOK` asks for another runbook for incident N; the name is that of its file in
  `catalogue/runbooks/`.
- `noise` counts the alerts, incidents and messages of a run.
- `people` lists everybody with a role, `person NAME --remove` takes a role away, and `refusals` lists requests
  that a role did not allow.
- `reject N --reason TEXT` rejects an action; a work order is created instead.
- `clear RESOURCE --note TEXT` allows actions again on a resource after an undo step failed.
- `mode advice` lets ACO only give advice again.
- `review N --export FILE` writes the review to a new Markdown file.
- `receive FILE` takes events into a run, one JSON object in each line. They are stored, not analysed.
- `load --check` shows the changes without saving them.
- Loading a source again removes the entries that its files no longer contain. Load the sample airport again if it was
  loaded by an earlier version.
- Of more than four similar entries, `incident` and `review` show three and the number of the others.
- `--json` gives output for programs, with all entries.
- `--db FILE` uses another database than `data/aco.db`.
- `--help` after a command lists its options.

## Documents and LLM support

Load documents and search them together with failure descriptions, runbooks and closed incidents:

```
python -m aco load-documents catalogue/documents
python -m aco ask "What tension should the belt have?"
```

Documents are `.md` or `.txt` files. Each starts with title, version, owner, date, language, the least role that may read it, and
whether it may be sent to an outside LLM; use the files in `catalogue/documents/`, which are invented, as a pattern.
A changed document needs a new version.

Without an LLM, `ask` lists the passages it found. To connect one, fill in `catalogue/assistant.json`, and put the key, if
the service needs one, into the environment variable `ACO_LLM_KEY`:

| Setting | Value |
|---|---|
| `format` | `chat-completions` for OpenAI and compatible services or local programs such as Ollama; `claude` for the Claude API |
| `address` | Address without `/chat/completions` or `/v1/messages`, such as `http://localhost:11434/v1`; `null` switches the LLM off |
| `model` | Name of the model |
| `form` | `schema` if the service can keep to a JSON schema, otherwise `json` |
| `outside` | `true` if the LLM runs outside the airport's systems |
| `seconds`, `queries` | Longest wait for an answer, and most additional queries for one task |

| Command | Result |
|---|---|
| `ask "QUESTION"` | An answer with its sources |
| `explain N` | A cause for incident N, with evidence for and against. If it differs from that of the rules, a person has to confirm the cause |
| `suggest N` | A runbook for incident N, or the draft of a new one. An admin always has to approve the action |
| `lessons --since DATE` | Drafts of preventive records from several closed incidents |
| `draft-report N`, `draft-report --since DATE` | Draft of a report; `--view airport` or `--view technical` |
| `drafts N`, `accept-draft N`, `decline-draft N --reason TEXT` | Show, accept or decline a draft; `drafts N --export FILE` saves it |
| `answers N`, `judge N --right` or `--wrong` | Show an earlier answer, and record whether it was right |
| `measure --start` | Compare the LLM with the rules in all scenarios; without `--start` only the number of requests is shown |
| `assistant` | Settings, number of uses and kinds of data sent; `--off` switches the LLM off, `--on` on again |

ACO asks the LLM only when a person uses one of these commands. The LLM only suggests. ACO marks a statement as unsupported if its source does
not exist or does not contain its figures. It cannot check whether a source proves a statement, so compare them. An outside LLM
never receives names of people, the key, or documents that are not marked for it.

## Language

ACO uses the language of your system if it is Chinese or English, otherwise English. To change it:

```
python -m aco lang zh-CN
```

`--lang en` changes it for one command. The web interface has its own switch at the top right. To add a language, copy `aco/locales/en.json` to a file named
after the language, such as `de.json`, and translate the texts.

## Your own data

| Files | Content |
|---|---|
| `catalogue/types/` | Resource types, one file each; a new file adds a type |
| `catalogue/relations.json` | Relation types and which end a failure affects |
| `catalogue/settings.json` | Confidence below which an entry waits (0.7), days until the next check (180), offset of the airport's time from UTC |
| `catalogue/metrics/` | Metrics of each resource type with unit, interval, limit, and safety limit with its advice |
| `catalogue/scenarios/`, `catalogue/faults/` | Simulated scenarios and the faults they use |
| `catalogue/points/` | Measuring points of each controller: protocol (Modbus TCP or BACnet/IP), address, unit, scale and valid range |
| `catalogue/failures/` | How MEC equipment fails: signs, differences from similar failures, checks, steps and source; load changes with `load-failures` |
| `catalogue/usual.json` | Usual values of the simulated metrics |
| `catalogue/analysis.json` | Limits of the analysis and retention periods |
| `catalogue/priorities.json` | Minutes until admins are told, and when repeated alerts are combined |
| `catalogue/flights.json` | What a flight needs and when, flights per hour for each flight load, when its passengers are in each area, and the simulated flight plan |
| `catalogue/crowding.json` | Possible measures against crowding in each area, and minutes below the limit until the advice ends |
| `catalogue/cooling.json` | Interval and least saving of cooling proposals, comfort ranges, and the values with which the cooling plant is calculated, all assumptions |
| `catalogue/learned.json` | Costs, cases and number of runs for `learn`, and repair times and costs for the advice, all assumptions |
| `catalogue/supplies.json` | Share of a circuit's limit from which ACO warns, minutes below it until the advice ends, and possible measures |
| `catalogue/targets.json` | Availability target of each service (99.95% in 30 days) and what measures it |
| `catalogue/runbooks/` | What can be done about which cause, with limit, check and undo step |
| `catalogue/inspections.json` | What is inspected regularly, and how often a day |
| `catalogue/actions.json` | Hours until a work order is due, by criticality |
| `catalogue/prevention.json` | Which preventive records a review proposes |
| `catalogue/figures.json` | Goals for detection and right causes, and least minutes for an approval |
| `catalogue/assistant.json` | Connection to an LLM |
| `catalogue/documents/` | Documents for `ask`; load changes with `load-documents` |
| `catalogue/airport/` | The sample airport; use it as a pattern for your own folder |
