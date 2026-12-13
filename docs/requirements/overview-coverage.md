# Overview coverage

Shows where each part of the overview document (v1.0, 2026-12-12, formerly in `specs/`) went. No row
is open, so the document is no longer needed.

## Batches

| Batch | Content | Change | Status |
|---|---|---|---|
| 1 | Core loop: resources, intake, incidents, actions, review; IT configuration fault | `add-resource-graph`, `add-incident-detection`, `add-governed-recovery` | Written |
| 2 | Roles, service targets, alert priority, risk evaluation, two more IT scenarios, improvement figures | `add-operations-priorities`, `add-it-scenarios`, `add-improvement-figures` | Written |
| 3 | Equipment data, failure-mode knowledge, baggage conveyor and escalator wear; table of airport systems | `add-equipment-monitoring`, `add-failure-knowledge`, `add-equipment-scenarios` | Written |
| 4 | Power, airfield lighting, boarding bridges, fire; flight and gate data | `add-flight-context`, `add-safety-critical-scenarios` | Written |
| 5 | Heating and cooling with passenger flow; flight peak across systems | `add-passenger-flow`, `add-cooling-advice`, `add-flight-peak-scenario` | Written |
| 6 | Learned trends (RL), LLM support, knowledge search, operator views; standards, sources, glossary | `add-learned-trends`, `add-assisted-analysis`, `add-operator-views` | Written |

## Sections

"Written" means the requirements are in the named capability. "Not carried over" means the content
is a technology choice or background, not a requirement.

| Section | Content | Destination | Status |
|---|---|---|---|
| 0 | Summary | Covered by the sections below | – |
| 1.1 | Airport problems and reference figures | [standards-and-sources.md](standards-and-sources.md); the scale is in `event-intake` | Written |
| 1.2 | Six questions the prototype answers | [acceptance.md](acceptance.md) | Written |
| 1.3 | Automation levels L0–L4 | L1–L3: batches 1 to 6. L4 (unattended operation): not in the prototype | – |
| 2.1 | Six-step loop, each step leaving a record | Batch 1 capabilities | Written |
| 2.2 | Platform layers and components | Not carried over; candidates are in the survey | – |
| 2.2 | User roles and permissions | `roles-and-access` | Written |
| 2.3 | One model for IT and equipment | `resource-graph`, `event-intake` | Written |
| 2.3 | New equipment system without core code changes | `resource-graph`, `equipment-data` | Written |
| 2.4 | Read-only use of flight and building data | `flight-data`, `equipment-data` | Written |
| 3.1 | Resource description, origin, confidence | `resource-graph` | Written |
| 3.2 | Relation types, failure direction, affected services | `resource-graph` | Written |
| 3.3 | Data objects and retention | `event-intake`, `action-governance`, `incident-review` | Written |
| 3.3 | Service targets; retention required by standards | `service-targets`; [standards-and-sources.md](standards-and-sources.md) | Written |
| 3.4 | Resource identifier, time base, incident window | `event-intake`, `incident-correlation` | Written |
| 3.5 | Equipment failure modes: symptoms, mechanism, evidence, feedback | `failure-modes` | Written |
| 4.1 | Tool selection | Not carried over; see the survey | – |
| 4.2 | Equipment protocols, local buffering, 72 hours without connection | `equipment-data` | Written |
| 4.3 | Normal ranges, grouping, cause ranking | `incident-correlation` | Written |
| 4.3 | Trends, forecasts, anomalies across several metrics | `condition-trends` | Written |
| 4.4 | Severity, suppression, silence, escalation, notification, error budget | `alert-priority`, `service-targets` | Written |
| 4.5 | Risk tiers, limits, rehearsal, undo, audit, advice-only | `action-governance` | Written |
| 4.6 | Review, knowledge, prevention | `incident-review` | Written |
| 4.6 | Recurrence and recovery figures over time | `improvement-figures` | Written |
| 4.7 | Controlled agents and tools | `assisted-analysis`, `knowledge-search`; [design-inputs.md](design-inputs.md) | Written |
| 5.1 | Airport systems: metrics, faults, actions, targets | [airport-systems.md](airport-systems.md), without departure control and security screening | Written |
| 5.2 | Scenario A: configuration fault, moved from departure control to flight information | Batch 1 capabilities | Written |
| 5.2 | Scenario A: next-day comparison | `improvement-figures` | Written |
| 5.3 | Scenario B: conveyor wear | `equipment-scenarios` | Written |
| 5.4 | Scenario C: cooling and passenger flow | `cooling-advice`, `passenger-flow`. Fast links between doors, lights and air stay with the building controls | Written |
| 5.5 | Scenario D: safety-critical systems | `action-governance`, `safety-critical-scenarios` | Written |
| 5.6 | Flight peak without a change | `scenario-replay`, `flight-peak-scenarios` | Written |
| 5.7 | Repeatable simulators and faults | IT: `scenario-replay`, `it-scenarios`. Others: `equipment-scenarios`, `safety-critical-scenarios`, `flight-data`, `passenger-flow`, `cooling-advice` | Written |
| 6.1–6.3 | Containers, ports, folders | Not carried over | – |
| 6.4 | Scale and retention | `event-intake` | Written |
| 6.5, 9 | Phases and final checklist | Batch order above; [acceptance.md](acceptance.md) | Written |
| 7.1 | Six areas to build | Capabilities of batches 1 and 3 | Written |
| 7.2 | Interface outline | [design-inputs.md](design-inputs.md) | Written |
| 7.3–7.4 | Build priorities and mistakes to avoid | [design-inputs.md](design-inputs.md); refusal scenarios in each spec | Written |
| 8.1 | Improvement figures | `improvement-figures`, `flight-data` | Written |
| 8.2 | Safety limits, read-only use | `action-governance` | Written |
| 8.2 | Domestic platforms, security grading, data governance | [design-inputs.md](design-inputs.md), [standards-and-sources.md](standards-and-sources.md) | Written |
| 8.3 | Standards | [standards-and-sources.md](standards-and-sources.md) | Written |
| 10 | Risks and open questions | [acceptance.md](acceptance.md); open questions below | Written |
| A–C | Sources and glossary | [standards-and-sources.md](standards-and-sources.md) | Written |

## Conflicts in the overview

| Subject | Conflict | Used in the specs |
|---|---|---|
| Alerts per incident | The target reads "10:1 → 5:1", but the configuration fault groups 12 alerts into one and stage 2 asks for at least 10:1. A higher figure is better in one place and worse in the other. | One incident per fault. The figure is shown without a goal. |
| Log retention | 30 days in 3.3, 14 days in 6.4 | 14 days, the prototype value |
| Event retention | 1 year in 3.3, 90 days in 6.4 | 90 days, the prototype value |
| Evidence and retention | Incidents are kept for ever, but the data that proves them expires | Evidence of an incident is kept with it |
| Preventive records | At least 3 after every incident | Only records that fit the cause; a fixed number invites filler |
| T1 actions | Open to IT only, yet "switch to a spare collection channel" also applies to equipment | T1 on airport equipment is raised to T2 |
| Cooling control | Every T2 setting change needs approval, but scenario C adjusts settings by itself within seconds | Proposals every 30–60 minutes with approval; fast control stays with the equipment |
| Equipment protocols | Four protocols are listed, but the scenarios need only two | Modbus TCP and BACnet/IP; others can be added |
| Lost connection | 72 hours refers to equipment control, yet control is meant to stay with the equipment | Equipment runs without ACO; ACO's readings are kept for 72 hours |

## Decisions by the user

| Date | Decision |
|---|---|
| 2026-12-12 | Roles are admin, user and viewer. This replaces the earlier business and technical roles |
| 2026-12-12 | 99.95% availability is enough for the prototype |
| 2026-12-12 | Whether an action may run depends on a risk evaluation, not on fixed times |
| 2026-12-12 | Several scenarios for both IT and MEC; none on departure control or security screening |
| 2026-12-12 | Approval rules in `roles-and-access` and `action-risk`, and the MEC scenarios in `scenarios.md` |
| 2026-12-12 | Cooling: ACO proposes settings every 30–60 minutes, an admin approves, controllers handle fast changes |
| 2026-12-12 | RL is used for worsening trends, both to detect them and to advise when to act |
| 2026-12-12 | The LLM is used for cause analysis, knowledge search, action proposals, lessons and reports |
| 2026-12-12 | Reviews need a readable export, no fixed form |
| 2026-12-12 | Users and admins import the resource data |
| 2026-12-12 | Chinese and English, following the i18n convention (`add-localisation`; not in the overview) |
| 2026-12-12 | Data may go to an outside LLM for the prototype |
| 2026-12-12 | Repeated alerts are combined and noise is reduced (`alert-priority`) |
| 2026-12-12 | Five analysis rules taken from Ongrid; see the survey |
| 2026-12-13 | The web interface is built as a whole at the end, after all other changes (`add-operator-views`) |
| 2026-12-13 | RL only detects worsening trends; a simple rule advises when to act. This replaces the decision of 2026-12-12 |
| 2026-12-13 | LLM support is built and tested with a stand-in first, for two formats: `chat-completions` and `claude`; a real model follows later |

## Left out

Unattended operation (level L4), a 3D model of the airport, a compliance score for reviews and
automatic blocking of network addresses.

## Open questions

None.
