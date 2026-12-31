# Guide

Commands by task. Start with the [README](../README.md); the tables of scores, tiers and risks are in the [reference](reference.md).

## Resources and sources

Ask what a failed database affects and what can stop a chiller:

```
python -m aco impact it:database:fids-01
python -m aco causes mec:chiller:ch-1
```

Find and show resources:

```
python -m aco find --domain MEC --location apt:area:east-pier --criticality P0
python -m aco find --type camera --system perimeter-alarm
python -m aco show mec:conveyor:cv-t3-012
python -m aco history mec:conveyor:cv-t3-012
```

Confirm uncertain entries. Until then, `impact` and `causes` do not use them:

```
python -m aco pending
python -m aco confirm mec:generator:gen-1 POWERS mec:circuit:it-a --by Li
```

Load a second source and decide where it disagrees. Until then, the value of the first source counts:

```
python -m aco load catalogue/second-source --source bhs-export --by Li
python -m aco conflicts
python -m aco decide 1 --use current --by Li
```

List entries that were not confirmed within the last 180 days:

```
python -m aco stale
```

## Incidents

Run a simulated fault, then look at the incident it caused: its possible causes with the evidence for and against
each, and the resources ruled out because their readings stayed normal:

```
python -m aco scenarios
python -m aco run configuration-fault
python -m aco incidents
python -m aco incident 1
python -m aco evidence it:database:fids-01 --since 2026-12-12T08:09 --until 2026-12-12T08:12
```

An incident has a priority from P0 (most urgent) to P3, with its reasons. `--view business` shows what it means
for the airport instead of the technical details. Read your messages, take charge of the incident, see the
downtime that each service has left, and report a problem:

```
python -m aco messages
python -m aco take 1 --by Wang
python -m aco incident 1 --view business
python -m aco services
python -m aco report apt:service:passenger-wifi --text "No connection at gate 12" --by Zhao
```

The business view also lists the flights that the incident affects or could affect, with their estimated passengers, and
shows the aircraft at each gate. In the simulated plan an aircraft arrives, stays at its gate for at least its turn time
and leaves as the next flight number; nothing lands or leaves from 00:00 to 06:00, so late arrivals stay overnight. See
the flight plan of the run, and find a time at which no flight needs a resource and no aircraft stands at it:

```
python -m aco flights
python -m aco flights SMP1032
python -m aco quiet mec:baggage-belt:01 --minutes 90
```

Flight data that is older than 15 minutes is marked, and the flight load then counts as unknown.

Supervisors and engineers receive messages about P0, P1 and P2. If nobody takes charge within 5, 15 or 60 simulated
minutes, the supervisors are told, and after the same time again the duty managers, who can then act on the incident. To receive fewer messages, and to see the business view at first:

```
python -m aco choices --priority P0,P1 --service apt:service:flight-displays-east --view business
python -m aco choices --reset
```

Announce maintenance. Alerts of these resources are then recorded, but open no incident until it ends:

```
python -m aco maintenance it:host:a-02 --from 2026-12-12T08:00 --until 2026-12-12T10:00 --note "New disk"
python -m aco maintenance --end 1
```

Record the cause you confirmed and close the incident. ACO notes whether you chose the first-ranked cause, another one
or one outside the list. Later incidents refer to it if they are similar, and say how its cause was confirmed:

```
python -m aco confirm-cause 1 it:database:fids-01
python -m aco close 1 --note "Setting restored by hand"
```

At first ACO only gives advice: it creates work orders with the steps that people should take. List and close
them:

```
python -m aco work-orders --run 1
python -m aco finish 1 --note "Setting restored" --by Zhao
```

## Actions and reviews

Let ACO act in the simulation. A run then stops its clock when an action needs your decision. Look at the
action, approve it, and let the run go on:

```
python -m aco mode act --by Li
python -m aco run configuration-fault
python -m aco action 2
python -m aco approve 2
python -m aco continue
```

`wifi-login-hangs` needs no decision: ACO restarts the login of the passenger Wi-Fi by itself, because the cause is likely
and the risk is low. Only applications with criticality P2 or P3 are restarted this way.

ACO tries each action on a copy of the simulation first, and checks the result afterwards. If the service
recovers, the incident is closed. If not, the action is undone and a work order is created. If the action only
changes to a standby, a work order for the repair stays open.

With `run NAME --ask-cause`, a run in `mode act` also stops once for each incident whose cause a person has to confirm. It
shows the calculated cause: the one that the ranking and similar earlier incidents together point to, with its reasons.
`incident N` shows it too. Confirm that cause or another one with `confirm-cause N RESOURCE`, then let the run go on with
`continue`, which also works without confirming. `conveyor-jam` is a scenario with an unknown cause.

Instead of confirming, `check-cause N` sends an engineer to check the calculated cause on site, and `check-cause N RESOURCE` another
one. The open work order for that resource then asks for the check first; without one, a new work order is created. After `continue`, the run stops once when 15 simulated minutes have passed
(`check_minutes` in `catalogue/actions.json`), also beyond the end of the scenario. You then play the engineer and state the
result with `finish N --note TEXT --cause RESULT`:

| Result | What follows |
|---|---|
| `right` | The cause is confirmed, and ACO proposes its action if there is one |
| A resource | This resource is confirmed as the cause instead |
| `unknown` | The checked resource is ruled out, and a work order to check the next calculated cause is created, if one is left |

A fire alarm stops all this: ACO withdraws and starts no action in the area, see [Safety-critical equipment](#safety-critical-equipment).

Read the review of a closed incident and decide about the follow-up work and the reference case it proposes:

```
python -m aco review 2
python -m aco accept 3 --owner Wang --due 2026-12-31
python -m aco decline 1 --reason "Already checked every month"
python -m aco follow-ups
python -m aco follow-up 1 --done --by Wang
```

## Equipment wear

Read the conveyors, sorters and escalators through their measuring points and find wear. This scenario simulates a
week:

The measuring points and failures were loaded at the [start](../README.md#start). Look at the points:

```
python -m aco points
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
python -m aco learn --by Li
python -m aco learned
python -m aco learned --use 1 --by Li
```

If only the learned version warns, ACO asks for an inspection and proposes no action until a person confirms the cause.
The warnings of the rule are always shown. `learned --stop` stops its use.

## Safety-critical equipment

For safety-critical MEC equipment ACO only gives advice: power, airfield lighting, boarding bridges, fire alarms,
escalators, lifts, the airport fence and staff doors. If a safety limit is exceeded, the incident becomes P0 at once,
all supervisors are told, and a work order says what people have to do or decide. `incident` also shows what runs on a UPS
and for how many minutes. Try a voltage dip:

```
python -m aco run voltage-dip
python -m aco incident 4
python -m aco work-orders
```

With a fire alarm, ACO withdraws waiting actions in the area, starts no new ones and undoes none; people receive work
orders. This lasts until a supervisor says that the alarm is over, also after the signal has ended. If a fire alarm panel sends
no data, actions in its area need two different people to approve. In this scenario a UPS battery overheats before the alarm:

```
python -m aco run ups-battery-hot
python -m aco incident 6
python -m aco alarms
python -m aco alarm-over apt:room:server-room-a --note "Fire brigade has left"
```

The incident of a fire alarm lists what else was abnormal in the area as a possible cause, not a proven one.

See which airfield lighting inspections are due or missed, and record one. Engineers and supervisors are told about missed ones:

```
python -m aco run lighting-insulation
python -m aco inspections
python -m aco inspected mec:light-circuit:runway-edge --note "One lamp replaced"
```

In `server-room-heat`, the cooling of a server room fails and its climate sensor reports the heat. In `camera-offline`, a camera at the
fence stops working, which puts perimeter protection at risk. ACO reads whether each camera is online and how many pictures per second it
sends, but no pictures.

The limits and the number of inspections per day are assumptions. Check them against the present standards.

With the failures loaded, the incident names the failures that fit the readings, the best first,
with the evidence for and against each and what is missing. The work order shows the first one. Closing it then needs
`--found` with what was found on site, unless this was already recorded for the incident: a name from `failures`,
`other` for another fault or `none` for no fault. These findings influence the order of failures in later incidents,
which also show them for resources of the same model:

```
python -m aco failures
python -m aco failures drive-bearing-worn
python -m aco finish 3 --note "Bearing replaced" --found drive-bearing-worn --replaced bearing
```

`--replaced` records a replaced part. The normal values are then learned again, which takes 3 days with readings.

The failure signs of the sample are mostly assumptions; each one states its source.

## Fence, staff doors, terminal lighting and operations center

ACO reads the fence and the staff doors but never opens, locks or resets them. An intrusion is an incident with P0: all
supervisors are told, and work orders say what to check and decide. If a fence controller sends no data, its sections are
`unknown`, not normal.

| Scenario | What happens |
|---|---|
| `fence-silent` | A fence controller fails, so three sections are not watched |
| `door-open` | A staff door stays open for more than 60 seconds |
| `access-slow` | A wrong setting of the access control system makes all staff doors slow; ACO proposes to undo it |
| `terminal-lights-circuits` | Light circuits fail in the departures hall |
| `terminal-lights-schedule` | A wrong schedule darkens the terminal in the evening; ACO proposes to undo it |
| `apoc-old-data` | The screens of the Airport Operations Center (APOC) show old data; ACO proposes a restart |
| `apoc-three-problems` | Terminal lighting, a door and the runway edge lights have a problem within ten minutes: three incidents, P2, P1 and P0 |

## Cooling and power

In `mode act`, ACO proposes every 60 simulated minutes a chilled water temperature that is expected to save at least 3% of
the energy of chillers and fans, or to bring an occupied area back into its comfort range. It is a T2
action, see the [reference](reference.md#actions). Without an approval it expires after 60 minutes and nothing changes:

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

See the load of the power circuits. For those that supply the chillers, `supplies` also shows the highest load expected within 60 minutes. Before it exceeds 95% of
the limit, supervisors receive one message, and `supplies` names the loads that can be reduced and possible measures.
Beyond the limit an incident is opened. `incidents` shows which overloads and circuits belong to the same
flight peak:

```
python -m aco run flight-peak
python -m aco supplies
python -m aco incidents
```

In `circuit-overload`, temporary cooling units overload the circuit of the east pier, and a work order says how to reduce its load.

`flight-peak-change` hides a faulty change in the same peak: it gets its own incident and a proposal to undo it.

`chiller-wear` simulates a week in which a chiller needs more and more energy. `incident N --view technical` shows how
much of the additional energy comes from the chiller, the weather and the passengers.

## Statistics over all runs

See whether operations improve: times to detect and recover, alerts per incident, right causes, the share of confirmed
causes that were ranked first, results of actions and repeated faults, with three goals. That share is shown from
`agreement_least` confirmations on, with a warning above `agreement_warn_share`: people may be confirming without
checking. `--show FIGURE` lists the incidents behind one figure. To compare with the time without ACO, run the same
scenario again in `mode advice`, or without actions:

```
python -m aco run configuration-fault --without-actions
python -m aco figures
python -m aco figures --show recover
```

The Reviews page also shows what ACO saved without a fault: after `cooling-day` in both modes, the energy of cooling on that day.
For equipment that only people may act on, as in `ups-battery-hot`, it shows how long before the safety limit ACO warned.

`figures 1-5 6-10` shows two ranges of runs side by side. `compare N N` compares two runs of the same scenario and
seed with different settings, for example one with `run NAME --limits fixed`, which uses only fixed limits. Such
comparison runs do not count in the statistics; only the command line starts them. The Reviews page shows the time that
ACO saved in the run shown and over all runs, from runs of the same scenario in both modes.

For each approval, and each cause confirmed after a run stopped for it, at least 3 minutes are counted, because a run
stands still while it waits. How long a fault lasts without
ACO is an assumption of the scenario. The statistics do not prove results at a real airport.

A fault is repeated if an earlier incident had the same confirmed cause and the same failure. If follow-up work was
accepted before, `review` and `follow-ups` ask for a check: a supervisor keeps it with `accept N` or withdraws it with `decline N`.

## Runs and data

List the runs, show rejected data, and remove data that is older than its retention period:

```
python -m aco runs
python -m aco quarantine
python -m aco expire --by Li
```

### Start again

`python -m aco reset` goes back to the state before the first run. Only an admin can do this. Stop `serve` and `collect` first.

| Removed | Kept |
|---|---|
| Runs, readings and flights | People, roles and refused requests |
| Incidents, actions, work orders, messages, announced maintenance | Airport, measuring points, failure signs |
| Reviews and follow-up work | Documents and the learned method |
| Answers and drafts of the LLM | Whether the LLM is used |
| The mode; ACO only advises again | |

Before that, `reset` saves the database next to it as `aco-before-reset-DATE-TIME.db`. View this copy by adding `--db FILE` to any
command. If a program was ended by force during a run, `reset` still regards the run as active; then use `--force`.
