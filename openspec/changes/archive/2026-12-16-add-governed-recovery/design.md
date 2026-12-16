# Design

## Context

Incidents carry ranked causes, a possible trigger and a confidence. A scenario runs from start to end in one
command, so nobody can act while the fault lasts. This change adds actions that a person approves during a
run, their check and undo, work orders, and the review after an incident closes. Evaluated risk, the approval
of two admins, roles and priorities follow in `add-operations-priorities`.

Figures marked "trial" were measured on 2026-12-12 on the development machine with a throwaway script.

Results of the built version, measured on the same day:

- Both scenarios gave the expected result with 20 seeds each, in advice-only mode, with prompt approval and
  with approval after 3 minutes. Every approved rollback was verified before the fault would end by itself.
- Sped up, one hour with 1,535 points stored all 686,015 readings. The slowest step took 0.65 of 5 seconds.

## Goals / Non-Goals

**Goals:**
- No path to an action avoids the safety checks.
- Every incident ends with a verified recovery, a work order, or a person who closed it.
- Any past action can be explained from its records.
- A further runbook or preventive rule needs only files.

**Non-Goals:**
- Real execution, user accounts, an LLM, screens.
- Risk evaluation and suggested times. The tier alone decides for now.
- Enforcing accepted change rules in another system.

## Decisions

### Two new areas

`graph` ← `signals` ← `incidents` ← `actions` ← `simulation` ← `reviews`

| Area | Content |
|---|---|
| `actions` | Runbooks, proposals, approval, execution, check, undo, work orders, mode |
| `reviews` | Reviews, preventive records, follow-up work |

`actions` comes before `simulation`, so it cannot read the scenario, its faults or its expected answer.
In each step `simulation` calls `actions` and hands it a *site*, an object with three functions:

| Function | Purpose |
|---|---|
| `covers(resource)` | Whether the resource is part of the running scenario |
| `rehearse(operations, since, until, points)` | The readings that a copy of the simulation expects after the operations |
| `carry_out(do, target, text)` | Carries out an operation and says whether it was completed |

Only `simulation` provides a site. This is the whole path to execution: without a running scenario there is
nothing that could carry out an action. `reviews` comes last, because it needs the start of the fault.

### A run waits for people
When advice-only mode is off, a run stops its clock and the command ends in these cases:

- An action is ready for approval.
- The cause needs confirmation, and a runbook fits the first candidate.

The run is then `waiting`. The person decides and enters `continue`. Each proposal holds a run once, so
`continue` without a decision goes on. `continue --minutes N` stops again after N simulated minutes, which
shows what happens when people decide late. In advice-only mode nothing is waited for, and `run` behaves as
it does today.

If an action is still being checked when the scenario ends, the run goes on until the check is finished.

Alternatives: a program that stays open and a web server were rejected. Both need a second way to send
commands, and a restart would lose the run.

### Values that depend only on seed, point and time
To go on later, in another program start, the simulation must give the same values as without the stop. Today
each point has a generator that counts on. It is replaced by one made from the seed, the point and the time.
Identifiers of events are formed the same way. The simulation then needs no saved state except the actions
carried out so far. The counts of readings in a row, which decide about alerts, are saved when a run waits.

Trial: stopped at 7 different minutes and opened again, the incident was identical to the uninterrupted run
each time. Opening takes 0.03 seconds. Both scenarios gave the expected result with 6 seeds each. The values
themselves differ from today's, so the saved outputs of the tests are renewed once.

### Runbooks are files
`catalogue/runbooks/<name>.json`:

```json
{
  "name": {"en": "Undo the configuration change", "zh-CN": "回滚配置变更"},
  "tier": "T2",
  "when": {"types": ["database", "application", "gateway"], "kinds": ["degraded"], "trigger": "setting"},
  "targets": "trigger", "most_targets": 1,
  "do": "restore_setting", "undo": "apply_setting",
  "steps": [{"en": "Set {setting} back to {before}", "zh-CN": "将 {setting} 恢复为 {before}"}],
  "undo_steps": [{"en": "Set {setting} to {after} again", "zh-CN": "将 {setting} 重新设为 {after}"}],
  "wait_s": 120, "check_s": 120
}
```

- `when` compares the type and kind of the cause, and whether there is a possible triggering change.
- `targets` is `trigger` (the changed resource), `cause`, or `alerting` (the alerting resources of `types`).
- `do` and `undo` name operations that the simulation knows. This change has `restore_setting`,
  `apply_setting` and `restart`.
- A runbook without `do` is advice and has the tier T3: its steps go into a work order.
- A runbook with `do` but without `undo`, `undo_steps`, `wait_s`, `check_s` or `most_targets` is refused on load. `restart`
  is the exception: it has nothing to undo and must say `"undo": null`.

If several runbooks fit, the one with more conditions in `when` is taken, then the first by name.

| Runbook | Fits | Tier |
|---|---|---|
| `undo-configuration` | A degraded cause with a triggering change of a setting | T2 |
| `add-capacity` | An overloaded application or gateway without a trigger | Advice |

A runbook with `restart` comes with the scenarios of `add-it-scenarios`. Here only the tests use one.

To undo a setting, its earlier value must be known. A change event can therefore also carry `setting`, `before`
and `after`. A change without them is still shown as a trigger, but no rollback is proposed from it.

### Tiers

| Tier | Meaning |
|---|---|
| T1 | Runs without approval |
| T2 | Runs after one person approved it |
| T3 | Advice and work order only |

The runbook states its tier. It is raised to T3 if any target is safety-critical, and from T1 to T2 if any
target belongs to the airport equipment (domain MEC). Nothing lowers it.

### Proposals
A proposal is made when the cause has not changed and no alert has joined for 60 seconds, or when the analysis
window closes. The window closes early when an action starts, because later data no longer shows the fault: in a
run with a rollback the score otherwise fell from 1.0 to 0.9. In the configuration fault this is 2.5 minutes after its start. A proposal holds the cause,
the steps, the targets, the affected resources and airport services from the graph, the tier and the undo
step. It is never changed. If the cause or targets change, it becomes `outdated` and a new one is made with a
new number. An approval names the number, so it covers exactly what was shown.

| Situation | Result |
|---|---|
| Cause likely or confirmed, runbook fits | Proposal, then rehearsal |
| Cause to be confirmed, runbook fits | Proposal that cannot run before the cause is confirmed |
| No runbook fits | Work order that says so |
| Cause unknown when the window closes | Work order with the next check of the incident |

### Checks before every action
These are made for the proposal, for the approval and again directly before execution, because the mode, the
graph or the incident may have changed. Any failure refuses the action and is recorded.

1. Advice-only mode is off.
2. The tier is not T3.
3. The run is not finished and all targets are part of the scenario.
4. The cause is likely or confirmed, and the incident is open.
5. The number of targets is within the limit of the runbook.
6. The targets are not a whole group.
7. No target is blocked after a failed undo.
8. The rehearsal was successful.
9. For T2: a person has approved this number.
10. The action has not started before.

A *group* is two or more resources in service with the same type and a common tag, such as the conveyors of
`line-a`. A resource without such partners is not a group; its proposal shows everything it affects.

### Rehearsal
The site builds a second simulation in memory from the scenario, the seed, the present state and the proposed
step. Faults that are active stay active, and later events of the scenario are left out, because a copy of a
real system would not know them either. The readings are compared with the normal ranges of the incident during
the same waiting and checking periods as after the action. Nothing is stored except the result, so rehearsal
data cannot mix with the run.

Trial: the rehearsal of the rollback takes less than 0.1 seconds. With the action 0 of 96 readings are outside
their range, without it 96 of 96.

To test what happens when the rehearsal was wrong, a scenario can state that an operation has no effect or is
not completed in the run. The rehearsal does not know this.

### Faults that an action can end
A fault file gets `"ended_by": ["restore_setting"]`. The operation ends the effects if it is carried out on the
target of the fault, with the same delays with which they spread. Undoing it brings them back. Every executed
operation is also a change event with the source `actions`, so later analyses can see it.

The faults of the two scenarios still end after 10 minutes without an action, as if somebody had repaired them
outside ACO. With prompt approval the action is verified before that.

### Check and undo
After `wait_s` the check lasts `check_s`. It succeeds if, during the whole check, no alert of the incident is
active, all readings of its alerting metrics are within their normal range, none of them is missing, and no
new alert joins.

| Result | What follows |
|---|---|
| Success | The action is `verified`. ACO closes the incident and notes the action as its recovery |
| Failure | The undo step runs, the incident stays open, a work order is created |
| Failure of a `restart` | There is nothing to undo; the incident stays open, a work order is created |
| Undo not completed | The incident is marked as urgent, and its targets are blocked |

`clear RESOURCE --note TEXT --by NAME` ends a block. Similar incidents then show the recovery action, which is
"not recorded" today. An incident gets only one automatic attempt for each runbook and target.
If it was merged into another one meanwhile, its actions count for that one.

### Records
`actions_proposal` and `actions_step` only grow. A step has the action, what happened, who or what did it, the
reason, the result, the time of the run and the real time. The state of an action is its latest step. Database
triggers refuse every change or deletion in both tables. This guards against mistakes in ACO, not against
somebody who edits the file.

`started` is written before the operation and can exist only once for each action. If the program stops between
`started` and the result, the action counts as failed and is never repeated. Its undo step runs.

### Advice-only mode
The mode is stored in the database as a list of switches with name and time; without an entry it is on.
`mode act --by NAME` turns it off, `mode advice --by NAME` turns it on again. In advice-only mode proposals are
still made and rehearsed, and their steps go into a work order.

### Work orders
A work order has the incident, the reason, the steps, the team, the due time, the state and the closing note.
The team is that of the target, or of the first candidate. The due time depends on the criticality of that
resource. The defaults in `catalogue/actions.json` are 1 hour for P0, 4 for P1, 24 for P2 and 72 for P3, by the
clock of the run.

One is created for advice, an unknown cause, no fitting runbook, too many targets or a whole group, a failed
rehearsal or check, a rejection, and an approval that nobody gave before the run ended. The same reason for
the same incident creates only one.

### Reviews are built from records
A review exists for every closed incident. Its text is not stored: it is built from the records whenever it is
shown, so it cannot differ from them. Every line carries the kind and number of its record, such as `alert 4`
or `action 1`, and `--json` gives the full record. An LLM can later improve the wording, not the facts.

| Part | From |
|---|---|
| Timeline | Change, first alert, cause, proposal, rehearsal, approval, execution, check, closing |
| Response times | Start of the fault from the simulation, first alert, verified recovery |
| Impact | Alerting resources, and the airport services behind them in the graph |
| Conclusions | Cause and trigger, marked as unconfirmed below the limit of 0.85 unless a person confirmed them |

- If no simulated fault fits the incident, the first abnormal reading is used as the start, and the review says
  so. Without a verified action, the recovery time is "not verified".
- Airport services have no measurements of their own. The review says "possibly affected", with the time from
  the first abnormal reading to the last return to normal of the alerting resources behind them.
- The time of a service is that of the alerting resources with the shortest failure path to it.
- An alert additionally stores when its metric was first back in range. Its end is 45 seconds later.
- The review says that the fault ended *after* the action, not because of it.

`review 1 --export FILE` writes the same review as Markdown. An existing file is not overwritten.

### Preventive records
`catalogue/prevention.json` holds rules: a condition as in `when` of a runbook, and the records to propose
with their texts.

| Condition | Proposed |
|---|---|
| Triggering change | Inspection item, change rule, failure mode |
| Overloaded, no trigger | Inspection item, capacity measure, drill scenario |
| Any other | Inspection item, failure mode |

- Proposals are stored the first time any command of `reviews` runs after the incident closed.
- Two are the same if kind of record, resource type, kind of cause and setting are equal. If it was accepted
  before, the old record gains a reference. If it was rejected before, the new proposal names that decision.
- An accepted failure mode is handed to `incidents`, which shows it in later incidents with the same resource
  type and kind of cause and at least half of the alerts in common. It does not change the ranking.
- A failure mode from an unconfirmed cause cannot be accepted.
- An accepted record becomes follow-up work with owner, due date and state. Without an owner or a decision the
  review is shown as incomplete.

### Tables

| Area | New |
|---|---|
| `incidents` | `incidents_watch` (saved counts of a waiting run), `incidents_failure_mode`; fields for urgent, recovery and first return to range |
| `actions` | `actions_proposal`, `actions_step`, `actions_block`, `actions_work_order`, `actions_mode` |
| `simulation` | `simulation_operation`; new state `waiting` |
| `reviews` | `reviews_reviewed`, `reviews_record`, `reviews_reference`, `reviews_follow_up` |

Areas that already exist get a new version. An older database is brought up to date when it is opened, in one
transaction, without losing data.

### Commands

| Command | Purpose |
|---|---|
| `mode [act\|advice] [--by NAME]` | Show or change advice-only mode |
| `continue [--run N] [--minutes N] [--real-time]` | Let the waiting run go on |
| `actions`, `action NUMBER` | List actions; show one with all its steps |
| `approve NUMBER --by NAME`, `reject NUMBER --reason TEXT --by NAME` | Decide about an action |
| `clear RESOURCE --note TEXT --by NAME` | End a block |
| `work-orders`, `work-order NUMBER` | List and show work orders |
| `finish NUMBER --note TEXT --by NAME` | Close a work order |
| `reviews`, `review INCIDENT [--export FILE]` | List, show and export reviews |
| `accept NUMBER --by NAME [--owner NAME --due DATE]`, `decline NUMBER --reason TEXT --by NAME` | Decide about a preventive record |
| `follow-ups`, `follow-up NUMBER [--owner NAME] [--due DATE] [--done] --by NAME` | Follow-up work |

`approve` only records the decision. The action runs when the run goes on.

## Risks / Trade-offs

- [The rehearsal uses the same model as the simulated airport] → It shows that the steps work in the model, not
  that they would work at a real airport. The scenarios with a wrong rehearsal keep the later check honest.
- [The clock stands still while people think] → Recovery times do not contain the time for the decision, unless
  `--minutes` is used. The review states this.
- [Names are typed, not verified, and anybody can turn the mode off] → Acceptable for one user. Roles follow in
  `add-operations-priorities`.
- [The fault may end by itself during the check] → The action would be verified wrongly. The review says
  "after", and the tests approve both early and late.
- [The due times of work orders use the clock of the run] → They pass only while a run goes on.
- [Other values from the simulation] → Runs made before this change are not comparable value by value with
  later ones. Their incidents stay readable.
