# Design

Status: agreed by the user and built on 2026-12-13.

## Context

Reviews already hold the time to detect, the verified recovery, the actions and the preventive records of each incident.
`noise` counts the alerts of one run. Nothing combines several runs or compares two of them.

A trial on 2026-12-13 ran six scenarios with three seeds each, in copies of the sample. The seeds gave the same results.

| Scenario | Usual ranges | Fixed limits |
|---|---|---|
| `configuration-fault` | Detected after 45 s, 12 alerts, right cause | Detected after 45 s, 11 alerts, right cause |
| `load-peak` | 4 alerts, cause likely | 2 alerts, right cause first, but a person has to confirm it |
| `stalled-feed` | Detected after 60 s | Detected after 75 s |
| `pier-network` | Detected after 30 s, 1 alert | The same |
| `conveyor-jam` | 1 incident | 2 incidents, one of them false |
| `flight-peak-change` | 2 incidents, both causes likely | 2 incidents, one cause has to be confirmed |

| Time until the readings are normal again | With an approved action | Without an action |
|---|---|---|
| `configuration-fault` | 195 s | 645 s |
| `flight-peak-change`, the incident of the change | 165 s | 2,130 s |

Three conclusions:

- The comparison named in the spec, `configuration-fault` with fixed limits, shows almost no difference. ACO shows this as it
  is. The other scenarios show where usual ranges help.
- The clock of a run stands still while ACO waits for an approval. The times with an action are therefore too good.
- The times without an action follow only from how long the scenario lets the fault last. They are assumptions.

## Goals / Non-Goals

**Goals:**
- Figures that can be traced to their incidents.
- Fair comparisons: the same fault, with everything that differs named.
- Shown as "not available" whenever there is nothing to calculate from.

**Non-Goals:**
- Charts. They come with the web interface.
- Proof of an improvement at a real airport.
- A single overall score.

## Decisions

### Reuse
No project in the survey compares repeated runs of one fault. No package is added.

### Commands

| Command | Result |
|---|---|
| `figures` | Figures of all runs, with the goals |
| `figures 1-5` | Figures of runs 1 to 5 |
| `figures 1-5 6-10` | Two periods side by side |
| `figures --show FIGURE` | The incidents from which one figure was calculated |
| `compare 3 7` | Two runs side by side |
| `run NAME --limits fixed` | A run that uses only fixed limits |
| `run NAME --without-actions` | A run in which ACO proposes nothing and the fault ends as the scenario says |

`figures` and `compare` can write a Markdown file with `--export FILE`. Every role may use them.

**Period:** A period is a range of runs. Simulated dates cannot be used, because every run of a scenario has the same date.

### Figures

| Figure | Calculation |
|---|---|
| Time to detect | Mean from the start of the fault to the first alert |
| Time to recover | Mean from the start of the fault until the readings are normal again, plus the time for approvals (see below) |
| Alerts per incident | Alerts of the incidents, divided by their number. No goal |
| Right cause among the first three | Share of the incidents whose cause the scenario names. If it names "unknown", only that is right |
| Actions with success, actions undone | Share of the actions that were carried out |
| Repeated faults | Number, see below |

- Each figure states from how many incidents it comes, and how many were left out, such as those still open.
- Merged incidents do not count. A fault without a known start has no time to detect.
- **Wear is separate:** it is detected after days and would hide every other time. It has its own line, in days, without a goal.
- **Comparison runs do not count:** runs with `--limits fixed` or `--without-actions` are left out of the figures and of repeats.

### Goals

| Goal | Shown as |
|---|---|
| Detected within 2 minutes on average | Met, missed or not available |
| Right cause among the first three in at least 80% | Met, missed or not available |
| Less time to recover than without ACO | Met, missed or not available |

The third goal uses only incidents in which an action was carried out. If the readings are not normal again by the end of a run, the
time until that end counts, because it lasted at least so long. The goal needs a run of the same scenario and seed with `--without-actions`. If it is missing, ACO names the command to
start it. ACO starts no run by itself.

**Time for approvals:** For each approval ACO counts the simulated time that passed, but at least 3 minutes (assumption). In the
trial, the time of `configuration-fault` with an action would then be 375 s instead of 195 s, still less than 645 s.

The values are in `catalogue/figures.json`.

### Comparison of two runs
- Each run stores what can change its result: kind of limits, with or without actions, mode, learned version, and the content of
  `analysis.json`.
- `compare` shows these differences first, then for both runs: time to detect, alerts, incidents, first cause with its
  score, time to recover, and whether the result was as expected.
- It is refused if scenario, seed or content of the scenario differ, or if nothing in the settings differs. Runs of older
  versions have no stored settings and are refused too. The reason is always shown.

### Repeated faults
- An incident is a repeat if an earlier one has the same resource, the same kind of cause and the same failure found on
  site, or none in both. Both causes must have been confirmed by a person. A likely cause is not enough.
- Running the same scenario again therefore gives a repeat once both causes are confirmed. This is intended.
- ACO shows whether an accepted preventive record of the earlier incident was in effect when the new run started.
- Failure modes are left out: they help to recognise a fault, not to prevent it.
- If it was, the record is marked "check: the fault came back" in `review` and `follow-ups`. An admin then keeps it with
  `accept N` or withdraws it with `decline N --reason TEXT`. No new command is needed.

### Marking
Every output starts with: "Based on simulated data. These figures do not prove results at a real airport." `--json` and the
Markdown file contain it too. Below the third goal ACO adds that its times depend on the assumed duration of the fault.

### Place in the program

| Part | Place |
|---|---|
| Figures, goals, comparison, repeats | `reviews`, new file `figures.py` |
| Settings and start time of each run | `simulation`, two new columns |
| Fixed limits for one run | `incidents` |
| No proposals and no work orders for one run | `actions` |

Existing databases are upgraded. Their runs count in the figures, but cannot be compared.

## Checks

| Check | Extent |
|---|---|
| While building | Tests of the changed areas |
| Figures | Calculated by hand for a few incidents, then compared |
| `configuration-fault`, `load-peak`, `conveyor-jam` with both kinds of limits | One seed each, since the trial showed no difference between seeds |
| `configuration-fault` with and without actions | One seed |
| Full test suite | Once, at the end |

Results of 2026-12-13, one seed each:

| Check | Result |
|---|---|
| `configuration-fault`, usual values and fixed limits | Both detected after 45 s with the right cause; 12 and 11 alerts |
| `load-peak` | Both detected after 45 s with the right cause; 4 and 2 alerts. With fixed limits a person has to confirm the cause |
| `conveyor-jam` | Both detected after 60 s; 1 and 2 incidents. With fixed limits the additional one is false |
| `configuration-fault` with and without actions | 375 s, of which 180 s are the assumed approval, and 645 s |
| Full test suite | 543 tests, 0 with problems, 392 s |

## Risks / Trade-offs

- [The time without ACO is an assumption] → Stated next to the goal. It shows how the calculation works, not a real saving.
- [3 minutes for an approval is an assumption] → A setting; longer waits in a run are counted in full.
- [A few runs give unstable means] → The number of incidents is always shown.
- [The user expects fixed limits to be clearly worse] → The trial shows this only for some scenarios, and ACO hides nothing.

## Decisions of the user
On 2026-12-13 the user agreed to count at least 3 minutes for an approval, and to use a range of runs as the period.
