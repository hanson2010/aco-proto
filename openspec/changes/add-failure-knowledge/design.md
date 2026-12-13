# Design

## Context

ACO reports that a conveyor is getting worse, but not which part. This change adds descriptions of failures, compares
them with the readings, and learns from what technicians find.

Figures marked "trial" were measured on 2026-12-13 with throwaway code, simulated readings of one conveyor and 100
seeds for each case.

## Goals / Non-Goals

**Goals:**
- The incident names the failure that fits best, with what speaks for and against it and what is missing.
- Every finding on site changes how much ACO trusts a description.
- A new failure needs only a new file.

**Non-Goals:**
- Scenarios for a loose belt and a jammed object. They follow in `add-equipment-scenarios`; here, tests contain them.
- Descriptions for IT components. The files allow them, but none are written now.
- Changing the ranking of causes. That says which resource is at fault; a failure mode says what is wrong with it.
- Automatic actions based on a failure mode.

## Decisions

### Sources of the descriptions
AssetOpsBench was examined on 2026-12-13 (repository and public data set, both Apache-2.0):

| Part | Use in ACO |
|---|---|
| Questions on which sensors show which failure, for 10 kinds of machines; no conveyors | The answers for electric motors confirm the signs of a worn bearing: vibration, temperature and current. Named as source |
| Failure modes in the repository: one sample for pumps, one for static equipment | None |
| Vibration diagnosis for bearings | None: it needs the raw vibration signal, and ACO reads one value every 5 minutes |
| Server for failure modes | None: it needs CouchDB, and asks an LLM for further failure modes |

The loose belt and the jam have no such source. What was found for baggage conveyors:

- A [tender for the Eastern Iowa Airport](https://flycid.com/wp-content/uploads/2025/06/ADDENDUM-1-Baggage-Handling-System-Upgrades_2025-0609.pdf)
  (2025) requires maintenance instructions for lubricating motor and pulley bearings, and for belt tracking and tension.
- A [thesis on Brussels Airport](https://iiw.kuleuven.be/onderzoek/eavise/mastertheses/callenscoolkens.pdf) (2012)
  calls jammed bags and bags lost by tracking two of the most common problems on its conveyors.
- No reliable figures were found on how often each failure happens.

The source of these two descriptions says "Assumption of ACO, not yet checked by maintenance staff". `incident` shows the
source of each failure. No data file is copied and no package is added.

### One file for each failure
Files are in `catalogue/failures/`. Each text has one version for each language.

| Field | Example: worn drive bearing |
|---|---|
| `name`, `types`, `part` | Worn drive bearing; conveyor; drive bearing |
| `function`, `failure`, `mechanism` | Drives the belt; runs roughly; grease or surface is worn, so friction and vibration rise |
| `signs` | Vibration rises slowly (required); motor current and bearing temperature rise slowly |
| `unlike` | Loose belt: belt tension is normal |
| `checks` | What to look at on site if a required reading is missing, for each metric |
| `steps` | Recommended action |
| `source` | Where the description comes from |

`load-failures` checks all files and stores them together or not at all. A refusal names the file and the missing part.
Who may load data may load them. `failures` lists them, `failures NAME` shows one with its versions and findings.

A changed file gets the next version number. Earlier versions stay stored. Each match stores the version it used.

### First three descriptions

| Failure | Required sign | Further signs | Unlike |
|---|---|---|---|
| Worn drive bearing | Vibration rises slowly | Motor current and bearing temperature rise slowly | Loose belt: belt tension normal |
| Loose belt | Belt tension falls slowly | Vibration rises slowly, belt speed low | – |
| Jammed object | Motor current jumps | Vibration jumps, belt speed low | – |

Jams are normally noticed by a light barrier that stays covered. This sign is added to the description when
`add-equipment-scenarios` brings the readings of light barriers.

### Belt tension as a new metric
Without belt tension, a loose belt cannot be told from a worn bearing with certainty. Conveyors get the metric
`belt_tension` in kN, every 5 minutes, judged like the other metrics that show wear, but downwards. Its limit and fall
are provisional. This adds one measuring point for each of the 12 conveyors.

Real conveyors often have no such sensor. ACO then works without it, as described under Missing evidence.

### Four states of a sign

| State | Meaning |
|---|---|
| Slow | The last 24 hours are beyond half of the clear change that `add-equipment-monitoring` defines, without a jump |
| Jump | The value is beyond the clear change, at least half of it came from one quarter of an hour to the next within the last 6 hours, and the 6 hours before were close to normal |
| Normal | Neither of them |
| Missing | No good reading within 3 intervals, or normal values are still being learned |

"Close to normal" means less than a third of the present change. Without this condition, advanced bearing wear was
sometimes taken for a jump. Metrics without `wear`, such as belt speed, count as changed when they leave
their normal range.

### Fit
The required sign has 2 points, every other sign 1. An `unlike` sign that is not normal gives 2 points against.

`fit = points for ÷ (points for + points against)`; missing signs count on neither side.

A failure fits if its required sign is present or missing, at least one sign is present, and the fit is at least 0.6.
If none fits, the incident states that the failure is unknown. Failures with a present sign that do not fit are shown
as ruled out, with the evidence against them: the loose belt, for example, by its normal tension.

| Trial, 100 seeds each | First at the end | Right failure first seen after |
|---|---|---|
| Normal week; more baggage; vibration up for one day | Unknown 100 | – |
| Worn bearing | Bearing 100 | 0.8 to 4.8 days, middle 2.5 |
| Worn bearing that also gets hot | Bearing 100 | 1.0 to 2.5 days, middle 1.8 |
| Loose belt | Loose belt 100 | 1.2 to 2.0 days, middle 1.5 |
| Loose belt, twice as fast | Loose belt 100 | 0.8 to 1.5 days, middle 1.2 |
| Jammed object | Jam 100 | 5 minutes |
| Worn bearing, no belt tension | Bearing 100, unconfirmed | 0.8 to 4.8 days, middle 2.5 |
| Loose belt, no belt tension | Loose belt 100, unconfirmed | 3.8 to 5.2 days, middle 4.5 |

With belt tension, a wrong failure was first in fewer than 1 of 100 judgements. Without it, a loose belt was taken for a
worn bearing in 13 of 100, always marked as unconfirmed, until the belt speed fell. These simulated faults were written
together with the descriptions, so the figures show that the rules work, not that the descriptions are true.

### Missing evidence
If a required sign or an `unlike` sign is missing, the match is marked as unconfirmed. Its work order then asks for the
check of this metric, such as "Measure the belt tension".

### When ACO compares
- For the confirmed cause of an open incident, otherwise for the first-ranked one.
- At every new ranking, and once an hour while the incident is open, because signs appear one after the other. A
  result is stored only if it differs from the one before.
- The last result stays as it is after a finding was recorded, after the incident was closed, and while no reading of
  the equipment arrives.

### Work orders
No further work order is created. An open work order of the incident shows the failure that fits best at present, its
recommended steps and the missing checks. When it is closed, it keeps what it showed.

### Finding when a work order is closed
`finish N --note TEXT --found NAME` records the finding with person and time. Instead of a name, `other` means another
fault and `none` means that nothing was wrong.

- If the work order shows a failure, closing it without `--found` is refused, and the message lists the names. If the
  incident already has a finding, `--found` can be left out.
- The suggestion was right if the finding names it, and wrong otherwise.
- `--replaced PART` stays as it is.

### Learning from findings
Each failure has, for each set of present signs, the number of right and wrong findings.

`trust = (right + 1) ÷ (right + wrong + 2)`

Failures that fit are ordered by fit × trust. Trust is 0.50 at first, 0.67 after one right finding and 0.33 after one
wrong one. It can change the order, but never hides a failure that fits, and never makes one fit. `incident` shows the
fit and "right in 2 of 3 earlier cases" instead of the product. Only findings recorded before the comparison count,
and an incident keeps the figures it used.

Alternative: let findings change the points of single signs. Rejected, because a few findings would then change results
in a way that nobody can check.

### Accepted records from reviews
`add-governed-recovery` lets an admin accept a failure mode as a short text. This stays. A review shows the finding.
If the finding names a described failure, no new failure mode is proposed. If it is `other`, the proposed record asks for
a new description file.

### Place in the program

| Part | Place |
|---|---|
| Reading and checking files, signs, matching | New files in `incidents` |
| Simulated falling values | `simulation`: the slope of a fault may be negative |
| Versions, matches, findings | New tables of `incidents`; existing records are kept |
| `--found` and the contents of work orders | `actions`, through the service of `incidents` |
| Finding in the review | `reviews` |

## Results

Measured on 2026-12-13 with the built program:

| Check | Result |
|---|---|
| `conveyor-wear`, 20 seeds | Worn bearing first at the end in all, fit 0.75; no other failure was first at any time; named without a break from day 4.6 at the latest |
| `conveyor-one-day`, 5 seeds | Failure unknown at the end in all; in one run the worn bearing was named for about an hour on day 1.5 |
| `conveyor-connection`, 20 seeds | As expected in all; no failure at the end |
| `conveyor-week`, `conveyor-more-load`, 5 seeds each | No incident |
| Loose belt and jammed object, one simulated run each | Named first |
| IT scenarios, 20 seeds each | Unchanged, no failure named |
| Database of the previous version | Incidents, actions and work orders kept |

## Risks / Trade-offs

- [The descriptions are assumptions, except the signs of a worn bearing] → Their source says so.
  Maintenance staff should check them before real use.
- [Two failures at once, such as a worn bearing and a loose belt] → The low tension speaks against the bearing, so
  ACO names the loose belt. The finding on site can record the other.
- [A jam on a conveyor that is already worn] → It is recognised only if the jump is clearly larger than the wear so far.
- [Few findings change the order] → Trust moves slowly, and the fit stays visible.
- [Repeated runs of the same scenario teach ACO its own simulation] → Findings count only when a person enters them.
