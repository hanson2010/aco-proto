# Design

Status: agreed by the user on 2026-12-13. Built on 2026-12-13.

## Context

The trend rule of `add-equipment-monitoring` reports wear after about 3 days and does not say when to repair. The user chose
reinforcement learning (RL) for both questions. The spec allows a learned result only if it beats the rule.

Figures marked "trial" were measured on 2026-12-13 with throwaway code: simulated hourly values of one conveyor, 18 days for
each run, and the rule as ACO uses it today. Learning used 16,000 runs, the comparison 8,000 other runs.

## Goals / Non-Goals

**Goals:**
- Find worn conveyors earlier than the rule, without more false warnings.
- Advise whether to watch, inspect or repair, and by when.
- Show for each version why it may or may not be used.

**Non-Goals:**
- Equipment other than conveyors. Escalators and chillers keep the rules.
- Learning from real equipment or during operation.
- Neural networks. They need a package and cannot be read by people.
- Starting an action. A learned warning alone leads at most to an inspection.

## Decisions

### Reuse
No project found fits. [Planning or Learning](https://arxiv.org/pdf/2609.13566) (2026) compares planning with RL for the
maintenance of bearings: planning suits cases that need strict reliability over a short time, RL can cost less if some
failures are acceptable. The trial below agrees with this. No code is copied and no package is added.

### Method for detection
Tabular Q-learning: ACO chooses every 6 hours between "wait" and "warn". Its result is a table that people can read.

| What it sees, from the last 2.5 days | Steps |
|---|---|
| Change of the worst metric, as a multiple of a clear change | 8 |
| Change of the second-worst metric | 5 |
| Growth within the last day | 5 |
| For how many half days in a row it has been growing | 5 |

| Event | Cost (assumption) |
|---|---|
| One day of wear without a warning | 1 |
| Limit reached without a warning | 40 |
| False warning | 100 |

A warning is given only after "warn" was chosen twice in a row.

### Trial: detection

| 1,000 runs each | Rule today | Rule corrected | Learned |
|---|---|---|---|
| Normal: false warnings | 0 | 0 | 0 |
| Worse for one day: false | 0 | 0 | 1 |
| One jump, then level: false | **174** | 52 | 1 |
| Slight harmless drift: false | 8 | 6 | 0 |
| Steady wear: middle day of the warning | 2.9 | 2.9 | 2.5 |
| Wear that gets faster | 2.9 | 2.9 | 2.4 |
| Wear with heat | 2.9 | 2.9 | 2.1 |
| Loose belt: middle day; missed | 3.6; 31 | 3.6; 32 | 4.0; 22 |

- The learned method is about half a day earlier for a worn bearing, and later for a loose belt.
- For slow wear it can be later than the rule: 95% were found by day 5.2, with the rule by day 3.7. The rule keeps
  working, so people never get a warning later than today.

### Correction of the rule
`add-equipment-monitoring` says that a single jump is not reported as wear. The trial shows that this is wrong in 17% of such
runs, for about one hour while the jump passes through the daily values. New condition: no more than 60% of the rise may have
come within 12 hours. This leaves 5% and does not delay the detection of wear. The comparison uses the corrected rule.

### Advice on when to step in
The trial compares three ways from the first estimate on. Costs are assumptions: a repair at night 2, in the morning peak 8,
in the afternoon 5, in the evening 6; a failure 60; every unused day 0.4; an inspection 1.

| 3,544 runs | Average cost of a run | Failures | Average unused days |
|---|---|---|---|
| First quiet time (today) | 4.29 | 0 | 6.3 |
| Last quiet time before the earliest estimate | **3.53** | 0 | 1.9 |
| Learned | 3.54 | 0 | 3.0 |

RL is not better than the simple rule here, because ACO already estimates the time left. **ACO therefore uses the simple
rule for this question, and RL only for detection.** The user agreed on 2026-12-13, which changes the decision of 2026-12-12.

| Situation | Advice |
|---|---|
| Only a learned warning | Inspect within 24 hours |
| Decline known, but not yet 3 days of it | Inspect |
| Earliest estimate more than 7 days away | Keep watching |
| Otherwise | Repair in the last quiet time that ends before the earliest estimate, or at once if there is none |

The advice shows the expected cost of acting now and of waiting. A work order takes its time from this advice. Quiet times
come from the flight plan.

### Learning and use of a version

| Command | Effect |
|---|---|
| `learn` | Admin only. Learns from simulated runs, compares with the rule and stores a new version |
| `learned` | Versions with their comparison, the reason if one may not be used, and which is in use |
| `learned --use N`, `--stop` | Admin puts a version that passed into use, or stops it. Person and time are recorded |

- A simulated week takes minutes, too long for thousands of runs. `learn` therefore creates hourly values from the same files
  (`usual.json`, `faults/`) as the simulation. Five seeds of each conveyor scenario then check the version in the full simulation.
- `learn` uses several processes and takes about 35 seconds with 10 processes.
- The same seed gives the same version. A version is never changed.
- Until an admin puts a version into use, ACO works as today.

### When it is better
All must be true on runs not used for learning:

1. It misses no more failures than the corrected rule.
2. It gives no more false warnings, in total.
3. The middle time until the warning is shorter over all runs with wear.

### No advice for unknown conditions
ACO gives no learned advice, and states the reason, if:

- the model of the conveyor was not in the learning runs;
- a metric is missing, or its normal value is still being learned;
- the present state occurred fewer than 20 times while learning.

### In the incident
- The learned warning is an alert of the kind "declining", marked "learned". It joins the incident of the same resource.
- If only the learned method warns, a work order asks for an inspection. The change to the standby line is proposed only
  after a person has confirmed the cause or the rule also warns.
- If only the rule warns, the incident shows it as today, with the note that the learned method keeps watching.
- The details show version, number of runs, the metrics, and "Learned from simulated equipment".

### Place in the program

| Part | Place |
|---|---|
| Warning, advice, versions, corrected rule | `incidents` |
| Learning runs and comparison | `simulation` |
| Costs, limits, number of runs | `catalogue/learned.json`, marked as assumptions |

## Checks

| Check | Extent |
|---|---|
| While building | Tests of the changed areas |
| New scenario: one jump that stays | 3 seeds, no decline |
| `conveyor-wear`, with and without a version in use | 2 seeds each |
| Other conveyor scenarios with a version in use | 1 seed each, no additional incident |
| Full test suite | Once, at the end |

Results of 2026-12-13:

| Check | Result |
|---|---|
| `learn` with 3 seeds, 8,000 comparison runs each | False warnings 0, 0, 2 (rule 31, 26, 24); missed 0, 0, 0 (rule 8, 10, 9); middle day of the warning 2.3 to 2.4 (rule 3.0). All three versions may be used |
| `conveyor-jump` | No decline with 3 of 3 seeds. It also passes without the correction of the rule, so a unit test proves the correction |
| `conveyor-wear` with a version in use | As expected with 5 of 5 seeds. The learned method warned 18 to 23 hours before the rule in 3 of them |
| Other conveyor scenarios with a version in use | `conveyor-week`, `-more-load`, `-one-day`, `-connection`, `-jam`, `-loose-belt`: as expected with 1 seed each, no additional incident |
| Full test suite | 504 tests passed in 6 minutes |

The end of the last known period with low flight load is unknown. The advice therefore names only the time that the repair needs.

## Risks / Trade-offs

- [Learned from a simulation that ACO also uses for its tests] → Stated with every advice. It proves the method, not its
  value for real conveyors.
- [The costs decide how early it warns] → They are in one file; a change needs a new version and a new comparison.
- [The rule still reports some jumps] → An inspection shows it; no repair follows from it.
- [Last quiet time leaves less reserve than the first] → The earliest estimate already assumes 1.5 times the fastest rise, and
  a repair at once is advised if no quiet time is left.
