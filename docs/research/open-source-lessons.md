# What ACO can learn from Keep, ProtoForge and Industrial-AIOps

Read 2026-12-17 on GitHub: source files and design documents of
[Keep](https://github.com/keephq/keep) (commit 4259398, release v0.55.0),
[ProtoForge](https://github.com/suoten/ProtoForge) (commit 37cc51b) and
[Industrial-AIOps](https://github.com/industrial-aiops/industrial-aiops) (commit da415d7). All three are
MIT-licensed. Nothing was installed, run or linked to ACO, and no code is copied: only ideas are taken.

## Conclusion

ACO already does most of what Keep does for alerts: repeats combined, alerts under announced
maintenance held and raised again if still active when it ends, one message per person, escalation
and noise figures. ProtoForge's scenarios are not repeatable: its fault injector draws from Python's
unseeded global random generator and spreads faults after wall-clock delays, whereas ACO runs use a seed
and a simulated clock. The most useful source is Industrial-AIOps, whose root-cause design is close to
ACO's and goes further in saying how far a verdict can be trusted.

| # | Lesson | From | Value for ACO | Effort |
|---|---|---|---|---|
| 1 | Watch for people confirming whatever ACO ranked first | Industrial-AIOps | High: accepted failure modes and judgements would otherwise teach ACO its own guesses | Small |
| 2 | Evidence against a candidate, and candidates excluded with the reason | Industrial-AIOps | High: a person sees why a resource is not the cause | Medium |
| 3 | A sensor that reports good quality but is stuck or drifting | ProtoForge's fault types | High: today a stuck vibration sensor would hide a wearing conveyor | Medium |
| 4 | How much history stands behind a confidence | Industrial-AIOps | Medium | Small |
| 5 | Shift handover report | Industrial-AIOps | Medium: operations centres work in shifts | Medium |
| 6 | Work-order findings as the confirmed cause | Industrial-AIOps | Medium: more confirmed causes without an extra form | Small |
| 7 | The reason for a reading's quality | ProtoForge | Medium: "out of service" or "set by hand" is not a fault | Small |
| 8 | What ACO can do with the data it has, and what is missing | Industrial-AIOps | Medium once real data is collected | Medium |
| 9 | Relations found in data are only proposals | Industrial-AIOps | Low now; a rule for later | Small |
| 10 | Delivery of notifications: retried, and recorded as delivered or failed | Keep | Low until real channels exist | Small |

## The lessons

### 1 The self-confirmation loop

Industrial-AIOps calls this the main way such tools fail: the tool says "bearing fault", the operator
confirms without checking, the case is stored, and the learned weights move towards what the tool
already believed. After a few months the tool is very sure and very wrong. Its answer: count a label
only when a person names the cause independently or overrules the tool, and record the rate at which
people agree with the tool. An unusually high rate is itself a warning.

ACO lets a user confirm any of the three candidates (`confirm-cause`), learns failure modes from
incidents, and gives the assistant people's earlier judgements. It does not record whether the
confirmed cause was the one ranked first.

**Take:** store with each confirmation whether it agreed with the first-ranked candidate, chose another
one or named a cause outside the list. Show the agreement rate among the improvement figures, and mark
failure modes learned from confirmations that only agreed.

### 2 Evidence against, and exclusions with a reason

Each Industrial-AIOps hypothesis has evidence, counter-evidence (today: signals whose timing contradicts
cause before effect), gaps and one next step. A cause supported only by signals after the onset is
graded `excluded` with the reason, because "ruled out, and why" stops people spending time on it, while
"scored low" does not. The rule is narrow: every item must be timed and all after the onset, so that an
exclusion never rests on missing data.

ACO lists supporting evidence per candidate and one next check when the cause is unknown. Resources known
to be normal are left out of the candidates without saying so.

**Take:** per candidate, list what argues against it (for example: it became abnormal after the
resources it would affect) and what is missing. Show resources that were ruled out, with the reason,
below the candidates.

### 3 Sensors that lie

ProtoForge separates sensor faults from equipment faults: a stuck value, a drift, added noise, a value
out of range, and for the connection intermittent loss, delay and total loss. It marks every such
reading uncertain or bad according to the fault's severity. A real stuck sensor often keeps reporting
good quality, which is the harder case.

ACO's scenarios cover a sensor whose controller marks the reading bad (`protocols-sensor`), late and
missing readings, and silent senders. A sensor that keeps reporting a normal value with good quality is
not covered, and nothing detects a reading that stops varying.

**Take:** a scenario in which the vibration sensor of a wearing conveyor sticks at a normal value while
current and temperature rise. ACO should notice that the reading no longer varies as usual, mark it
uncertain and name the sensor as a possible cause beside the conveyor.

### 4 Reliability beside confidence

"90% from a site with three recorded cases is not 90% from a site with three hundred." Industrial-AIOps
reports with every verdict whether default or learned weights were used and how many confirmed incidents
shaped them.

**Take:** when ACO recognises an accepted failure mode or learned trend, show how many confirmed
incidents it rests on.

### 5 Shift handover

Industrial-AIOps produces a shift brief from stored data only: drift, data quality, control loops and
alarms for a declared window, each section with its evidence and its completeness, and marked as
awaiting human confirmation. A missing alarm log is reported as missing, not as a quiet shift.

**Take:** a handover page and export for a chosen shift: incidents opened, closed and still open,
decisions taken, maintenance, declining equipment and what nobody has confirmed yet. It reuses records
that ACO already keeps.

### 6 Labels as a by-product of work

People do not fill in forms to teach a tool. Industrial-AIOps takes its labels from what was actually
done after a diagnosis, recorded anyway in its audit, and asks a person at most for one click among the
ranked hypotheses or "none of these", never for free text. Dismissing a false alarm is a label too.

ACO already asks for the finding when a work order based on a failure mode is closed, and records
whether the match was correct. The finding does not confirm the cause of the incident.

**Take:** when a work order is closed with a finding, treat that finding as the confirmed cause of its
incident, unless a person already confirmed another one.

### 7 Why a reading is uncertain or bad

ProtoForge follows the OPC UA quality codes: besides good, uncertain and bad, each has a reason, such as
not connected, sensor failure, device failure, out of service, last usable value or local override.

ACO stores good, uncertain or bad without a reason.

**Take:** keep the reason when a protocol gives one. "Out of service" and "local override" then explain
a value without raising an alert, and "not connected" joins the alert for a failed connection.

### 8 What can run with the data at hand

Industrial-AIOps has a readiness check that lists, for each capability, whether it can run now and what
is missing, for example "baseline warning: needs 7 days of samples, has 0". It only reports; it never
guesses what a person has to provide.

**Take:** when collection from real equipment begins, show per area what ACO can already do (normal
ranges, trends, learned trends) and what data it still needs.

### 9 Where knowledge comes from

Industrial-AIOps marks every piece of site knowledge as declared by a person, derived from data with
evidence, or suggested by a heuristic, and never reasons with a suggestion that nobody confirmed.
Signals that occur together only produce a request to confirm a relation, never an edge: when one
conveyor stops, everything after it is correlated.

**Take:** keep ACO's graph declared. If ACO later finds relations in data or in documents, they become
proposals for a person, like the preventive records of reviews.

### 10 Delivery of notifications

Keep's workflow steps can be retried a set number of times at a set interval, and can be throttled to
"once until resolved".

ACO's messages stay inside ACO, sent once to each person.

**Take:** when a real channel such as e-mail is added, record per message whether it was delivered,
retried or failed, and count only delivered messages as notifications in the noise figures.

## Not taken

- **Keep's rule and workflow engines:** CEL rules, workflow files and provider plugins are general
  tools for many sources. ACO groups by its graph and has fixed runbooks.
- **Incidents that resolve themselves:** Keep can resolve an incident when its alerts end. ACO keeps
  closing for a person, who must state why.
- **Incidents shown only after a threshold:** Keep can hold an incident back until enough alerts or
  all named conditions arrive. ACO's detection against normal values already decides when an alert
  counts.
- **ProtoForge's protocol servers and alarm storms:** ACO simulates its own devices; its unstable-alert
  and scale requirements cover chattering and load.
- **Industrial-AIOps' tool governance, MCP server and edge deployment:** ACO is one program with its
  own approvals and risk tiers.

## Sources

- Keep: `keep/rulesengine/rulesengine.py`, `keep/api/bl/maintenance_windows_bl.py`,
  `keep/api/bl/dismissal_expiry_bl.py`, `keep/api/alert_deduplicator/alert_deduplicator.py`,
  `keep/api/models/rule.py`, `keep/throttles/one_until_resolved_throttle.py`, `keep/step/step.py`
- ProtoForge: `protoforge/simulation/fault/models.py`, `fault/injector.py`, `fault/propagation.py`,
  `simulation/quality.py`, `simulation/alarm_behavior.py`, `testing/baseline.py`
- Industrial-AIOps: `docs/RCA.md`, `docs/HLD.md` (sections 9 and 12), `docs/SHIFT-BRIEF.md`,
  `docs/PROCESS-DRIFT.md`
