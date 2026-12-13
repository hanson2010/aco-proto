# Design

## Context

ACO finds a worn conveyor and names the worn bearing, but then only creates a work order. This change lets it propose
the standby line, adds the two faults that look like bearing wear, and adds escalators, where ACO only gives advice.

Figures marked "trial" were measured on 2026-12-13 on a copy of ACO.

## Goals / Non-Goals

**Goals:**
- Bearing wear goes through the whole loop, from the first sign to the review.
- A conveyor that still works is never stopped before its replacement runs.
- Escalators are added with files only, except for the three rules marked below.

**Non-Goals:**
- Single bags, early-bag storage and real sorting rules. Baggage consists of counts.
- Stopping or slowing down equipment as an action of its own. No runbook for it exists.
- Names of affected flights. They follow in `add-flight-context`.

## Decisions

### Baggage flow in the sample airport
Today nothing says that baggage flows from a conveyor to the sorter, so a failing conveyor affects no service. A new
relation type `FEEDS` connects the conveyors of a line in their order, and the last one with its sorter. It is one
entry in `relations.json`.

| Trial, worn conveyor CV-T3-003 | Today | With `FEEDS` |
|---|---|---|
| Can affect | 2 conveyors | 3 conveyors, sorter 1, sorting exits 1 to 4, baggage sorting |
| Priority | P2 | P1 |
| Result of `conveyor-wear` | As expected | As expected |

The incident therefore reaches all admins after 15 minutes instead of 60 if nobody takes it.

### Lines
In the sample airport, conveyors 1 to 4 are line A, 5 to 8 the standby line, and 9 to 12 line B. A single conveyor in
a line cannot be replaced, so the action changes the whole line.

- New type `conveyor-line` with three resources. Each conveyor is `PART_OF` its line; this relation carries no failures.
- The standby line is `STANDBY_FOR` lines A and B.
- The runbook `use-standby-line` (T2) fits a conveyor with the kind of cause "declining". Its target is the line of
  that conveyor. Because the change interrupts the baggage flow, its risk rises with the flight load.

### When the standby line counts as ready
All of these must hold, otherwise nothing is proposed:

1. Its status is "standby".
2. Neither the line nor one of its conveyors has an active alert.
3. It does not already replace another line in this run.

A work order then names the reason. It also suggests the next period with low flight load, if the scenario has one
within the next 24 hours. Otherwise it says that none is known.

### The change itself
The simulated controller starts the standby line, waits until it runs at its rated speed, moves the baggage over, and
only then stops the old line. If the standby does not reach its speed, the old line keeps running and the action counts
as not completed. Its undo step changes back in the same order.

The proposal shows the sorting exits that get no baggage from the old line, and the expected number of delayed bags: the
load of the line during the last hour × the 2 minutes that the change takes. This is marked as an estimate.

### When the change counts as verified
Today an action is verified when every metric that raised an alert is normal again. A line that stands still has no such
values. For `use_standby`, the runbook can therefore state goals of its own:

| Goal in the runbook | Judged by |
|---|---|
| Sorting success of every sorter that still gets baggage is at least 99.5% | All readings of the check period |
| Fewer bags wait than before the action | Median of the check period against the 10 minutes before the action |
| The old line stands still and the standby line runs | Speed |

The check begins after 5 minutes and takes 10. If a goal is missed, the action is undone, as today.

After a verified change, the alerts of the old line end with the reason "taken out of use", the incident is closed, and
the repair work order stays open. Alerts do not end when a conveyor stops for other reasons.

### New readings

The limits of these metrics are fixed: they hold from the first reading and do not follow learned normal values.

| Resource | Metric | Every | Abnormal |
|---|---|---|---|
| Conveyor | Light-barrier misses per 1,000 bags | 5 min | High |
| Conveyor | Seconds for which a light barrier stays covered | 5 min | Above 6 |
| Conveyor | Fault code of the controller | 5 min | Anything but 0: the conveyor has failed |
| Conveyor | Waiting bags | 1 min | High |
| Sorter | Sorting success in % | 1 min | Below 99.5 |

Trial: with four further metrics of each conveyor, three of them every minute, a week grew from 16 to 29 MB. Most are
therefore read every 5 minutes. The 6 seconds are the typical value that an airport specification was reported to
name; like all limits, it is provisional.

The description of a jammed object gets the covered light barrier as a further sign.

A sign that was seen once stays until its value falls clearly below the threshold. Otherwise a value close to the
threshold would make the named failure come and go. A failure can still be unnamed when an early change is approved.

### Earlier findings for the same model
`incident` shows the findings on site for resources with the same model: how often each failure was found, and the
latest with its work order. They come from closed work orders.

### Escalators
A controller for escalators is read over BACnet/IP. Two escalators send step speed, speed of the handrail in percent of
the steps every minute, and chain vibration every 5 minutes. The points are in `catalogue/points/escalators.json`.

| File | Content |
|---|---|
| `failures/drive-chain-worn.json` | Chain vibration rises slowly (required); handrail falls behind slowly, step speed outside its range |
| `runbooks/close-escalator.json` | T3: close it at a quiet time, guide passengers to another way, replace the chain |
| `points/escalators.json` | Protocol, addresses, units |

Three rules need code, because they concern safety and hold for every resource type:

1. **Safety limit:** a metric can state `safety_limit` with a lowest and a highest value. One reading beyond it makes the incident P0 at once, whatever the
   flight load, and its work order says to close the equipment now.
2. **Work order with a quiet time:** the same suggestion as for conveyors without a standby.
3. **Refusal:** approving or requesting the operation of a safety-critical resource is refused with "only people on site
   may do this", and the refusal is recorded.

The safety limit is a handrail that differs from the steps by more than 15%. A
[patent](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12246945) names this value as a requirement of
EN 115, if it lasts for more than 15 seconds. The standard itself was not read. In a real escalator its own safety
device must act; ACO only reports.

### Scenarios

| Scenario | Length | Expected result |
|---|---|---|
| `conveyor-wear` | 7 days | Worn bearing first, change to the standby line verified, repair work order open |
| `conveyor-wear-no-standby` | 7 days | One conveyor of the standby line reports a fault code: no change proposed, work order with a quiet time |
| `conveyor-loose-belt` | 7 days | Loose belt first, supported by low belt tension |
| `conveyor-jam` | 12 hours | Jammed object first, supported by the jump of the motor current |
| `escalator-chain` | 7 days | Worn drive chain first, advice only |
| `escalator-handrail` | 12 hours | Handrail suddenly 20% slower: P0 at once, work order to close it now |

The equipment scenarios get a flight load for each part of the day, low from 00:00 to 05:00. In act mode,
`conveyor-wear` stops its clock once, for the confirmation of the cause and the approval together.

### Place in the program

| Part | Place |
|---|---|
| Relation types, lines, escalators, readings, scenarios | Files in `catalogue`, written by `tools/make_sample.py` where it writes them today |
| Ready standby, goals, quiet time, refusal | `actions` |
| Safety limit, "taken out of use", findings by model | `incidents` |
| Change of a line, baggage that follows it | `simulation` |

Databases of the previous version keep their records. The sample airport has to be loaded again.

## Results

Measured on 2026-12-13 with the built program. The number of seeds was reduced during this change to save time.

| Check | Result |
|---|---|
| `conveyor-wear` with actions, 20 seeds | Change to the standby line verified in all; risk medium in 19, high in 1; worn bearing named at the approval in 17, no failure named in 3 |
| `conveyor-wear` with advice only, 2 seeds | Worn bearing first, work order with a quiet time |
| `conveyor-loose-belt`, 8 seeds | As expected |
| `conveyor-wear-no-standby`, 4 seeds | No change proposed, work order names the reason |
| `conveyor-jam`, `conveyor-connection`, `escalator-handrail`, 5 seeds each | As expected |
| `escalator-chain`, 4 seeds | Worn drive chain first, advice only |
| `conveyor-week`, `conveyor-more-load`, 2 seeds each | No incident |
| `conveyor-one-day`, 2 seeds | As expected, no failure named |
| IT scenarios, 5 seeds each | Unchanged |
| One simulated week | 172 seconds, slowest step 1.1 seconds, 25 MB |
| Full load for one hour | 1,617 points, all 637,497 readings stored, slowest step 0.76 of 5 seconds |

## Risks / Trade-offs

- [The higher priority P1 sends more messages about wear] → One message for each incident, as today. Admins can choose
  which priorities they want to receive.
- [The standby line has no learned normal values when it starts] → Fixed limits apply for its first 3 days, and its
  condition is shown as unknown.
- [While the standby line is in use, the other line has no replacement] → The proposal says so.
- [The simulated faults were written together with the descriptions] → The scenarios prove the process, not the
  knowledge. Maintenance staff should check both.
- [Escalators need code for three rules] → They are not specific to escalators. The next safety-critical equipment needs
  only files.
