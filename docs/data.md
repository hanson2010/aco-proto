# Your own data

| Files | Content |
|---|---|
| `catalogue/types/` | Resource types, one file each; a new file adds a type |
| `catalogue/systems.json` | Owning systems, in the order of the pages: a key such as `perimeter-alarm` with its name. A resource names one of them in `system`; optional, and not for places and airport services |
| `catalogue/relations.json` | Relation types, the name of each side (`name` from the source, `reverse` from the target) and which end a failure affects |
| `catalogue/settings.json` | Confidence below which an entry waits (0.7), days until the next check (180), offset of the airport's time from UTC |
| `catalogue/metrics/` | Metrics of each resource type with unit, interval, limit, and safety limit with its advice |
| `catalogue/scenarios/`, `catalogue/faults/` | Simulated scenarios and the faults they use. `story` explains a scenario to people: `about`, `events` and `answer` |
| `catalogue/scenario-groups.json` | Groups and order in which scenarios are listed, by what has the problem; a scenario without a group comes last |
| `catalogue/points/` | Measuring points of each controller, device or service: protocol, address, unit, scale and valid range, see [Measuring points](protocols.md#measuring-points) |
| `catalogue/certificates/` | Certificates that ACO trusts for HTTPS |
| `catalogue/failures/` | How MEC equipment fails: signs, differences from similar failures, checks, steps and source; load changes with `load-failures` |
| `catalogue/usual.json` | Usual values of the simulated metrics |
| `catalogue/analysis.json` | Limits of the analysis and retention periods |
| `catalogue/priorities.json` | Minutes until supervisors, and after the same time again duty managers, are told, and when repeated alerts are combined |
| `catalogue/flights.json` | What a flight needs and when, flights per hour for each flight load, when its passengers are in each area, and the simulated flight plan |
| `catalogue/cooling.json` | Interval and least saving of cooling proposals, comfort ranges, and the values with which the cooling plant is calculated, all assumptions |
| `catalogue/learned.json` | Costs, cases and number of runs for `learn`, and repair times and costs for the advice, all assumptions |
| `catalogue/supplies.json` | Share of a circuit's limit from which ACO warns, minutes below it until the advice ends, and possible measures |
| `catalogue/targets.json` | Availability target of each service (99.95% in 30 days) and what measures it |
| `catalogue/runbooks/` | What can be done about which cause, with limit, check and undo step. ACO never writes here: runbooks accepted from drafts are in the database; `runbooks NAME --json` gives one as a file for the catalogue |
| `catalogue/inspections.json` | What is inspected regularly, and how often a day |
| `catalogue/actions.json` | Hours until a work order is due, by criticality |
| `catalogue/prevention.json` | Which follow-up work and reference cases a review proposes |
| `catalogue/figures.json` | Goals for detection and right causes, least minutes for an approval, and when the share of confirmed causes that were ranked first warns |
| `catalogue/assistant.json` | Connection to an LLM; `assistant.local.json` beside it holds the settings of this computer and is not kept by git |
| `catalogue/documents/` | Documents for `ask`; load changes with `load-documents` |
| `catalogue/airport/` | The sample airport; use it as a pattern for your own folder |
