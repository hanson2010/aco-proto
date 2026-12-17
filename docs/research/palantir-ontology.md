# What ACO can learn from the Palantir Ontology

Read 2026-12-16 in Palantir's public Foundry documentation (sources at the end). Palantir's software is
proprietary and was not used, so everything here comes from its documentation. Only ideas are taken.

## What the Ontology is

The Ontology is a layer over an organisation's data that names the real things in it and what people
may do with them. Every Palantir application, and every AI agent, works through it.

| Part | Palantir | Closest in ACO |
|---|---|---|
| Object type | Schema of a real thing or event; objects are its instances | Resource types in `catalogue/types`, resources in `catalogue/airport` |
| Property, shared property | A characteristic; a shared one is defined once for several types | Type `fields`; the common fields in `aco/graph/checks.py` |
| Link type | Relation between two object types, with a name and API name for each side | Relation types in `catalogue/relations.json`, with one name and the side that is affected |
| Interface | A shape that several object types implement: properties, link and action constraints | None; runbooks list types and kinds (`when.types`) |
| Action type | One transaction of edits, with parameters, rules, submission criteria, side effects and permissions | Commands such as `close`, `approve` and `confirm-cause`; runbooks with risk tiers |
| Action log | Each successful action becomes an object linked to everything it edited | `incidents_event` per incident, which cannot be changed; actions and work orders in their own tables |
| Function | Code that reads objects and returns results or edits | Area functions in `service.py` |
| Scenario (beta) | A sandbox branch of the Ontology for "what if" edits, compared and merged later | Simulation runs, rehearsal of steps on a copy, `measure` on a copy of the database |
| Status | Each type, property, link and action is experimental, active, deprecated or example | None; catalogue files are simply changed |
| Agent tools | An LLM queries configured object types and properties, calls functions, and runs actions automatically or after confirmation | The assistant reads six kinds of records, answers to a schema and only drafts |

## Conclusion

ACO's design already follows the Ontology where it matters most. Data has a typed model of real things
and relations (the graph). Changes go through governed actions with risk and approval. The LLM only
proposes. Simulation is a sandbox. What Palantir does better is to treat **actions and decisions as
data in their own right**. Lessons 1 to 3 are worth doing; the rest are small or later. Lessons 1, 3 and 5 were built on 2026-12-16.

| # | Lesson | Value for ACO | Effort | Built |
|---|---|---|---|---|
| 1 | Say why an action is blocked before a person tries it | High: closing incident 1 was refused only after the click (2026-12-16) | Small | `incidents.why_not_close`; reasons beside the disabled close button and in `aco incident` |
| 2 | One decision log for all areas, linked to what each decision changed | High: figures, reviews and the LLM can use the decisions | Medium |  |
| 3 | Write back how people judged the LLM, and let it look up earlier judgements | Medium: improves suggestions without retraining | Small | `judgements` records, added to every explanation |
| 4 | Capabilities (interfaces) shared by several types | Medium: runbooks and rules name capabilities instead of type lists | Medium |  |
| 5 | A name for each side of a relation | Low: clearer panels and diagrams | Small | `reverse` in `relations.json`; `aco show` and the resource panel |
| 6 | Rules that depend on where an action runs: simulation or real data | Medium once real data is collected | Small |  |
| 7 | Status of catalogue entries: experimental, active, deprecated with a replacement | Low for a prototype | Medium |  |

## The lessons

### 1 Submission criteria: why an action cannot be done, shown in advance

Palantir separates **permissions** (who may use an action) from **submission criteria** (whether this
action, with these values, may be submitted now). Each criterion is a condition on the user, the
parameters or where the action runs, and has its own failure message, which the applications show
before submission. Criteria can be tested on their own.

ACO checks rights with `people.need` and the rest inside each function, which raises a refusal with a
reason. The web pages learn of a refusal only after the click. Example: `close` with active alerts.

**Take:** let an area say, for a command and its values, whether it would be refused and why, without
doing it; the pages then show the reason beside a disabled button. The refusals stay where they are, so
the command line keeps working the same way.

### 2 The action log: decisions as data

Each successful action becomes one log object with the action type and version, time, person, parameter
values, the objects it edited, side effects such as notifications, and whether it was reverted. One
action that closes ten alerts gives one log object linked to all ten. The purpose, in Palantir's words, is
to "capture decisions", not only data changes.

ACO already keeps events that cannot be changed, but per incident (`incidents_event`), and decisions
outside incidents sit elsewhere: approvals and rejections in `actions`, postponed maintenance, accepted
drafts, choices of mode. Figures such as "time to decide" or "decisions later undone" need queries over
several tables.

**Take:** one record per decision across areas (who, when, which command, values, what it changed,
undone or not), kept by `people` or a small shared table, and shown on the incident timeline and in
reviews. The existing tables stay as they are.

### 3 Human feedback written back for the LLM

AIP Logic's advice: when people review an LLM suggestion, store their verdict and the decision they made,
and let the LLM query earlier suggestions of the same kind before it answers.

ACO stores whether a person marked an answer right or wrong (Reviews page) but does not give that back
to the model.

**Take:** add the verdicts of earlier answers about the same resource or failure to what the assistant
can read (a seventh kind of record next to `readings`, `events` and the others), marked as people's
judgements.

### 4 Interfaces: capabilities shared by types

An interface describes a shape (properties, link and action constraints) that several object types
implement, so that one workflow can handle all of them.

In ACO, all 15 runbooks name lists of types. For example, a runbook's `when.types`
must be updated whenever a type is added.

**Take:** let a type declare capabilities such as `powered`, `has_standby`, `wears` or `serves_flights`,
each with the fields and metrics it requires, and let runbooks and rules name capabilities. Do this
when the next type is added.

### 5 Both sides of a relation are named

A Palantir link type has a display name and API name for each side, so "powers" and "powered by" need no
second link type.

ACO's relations have one name, and the resource panel shows only "Depends on" and "Needed by".

**Take:** add a `reverse` name to each relation type in `catalogue/relations.json`, in both languages.

### 6 Different rules in a sandbox

Submission criteria can test whether an action runs in a scenario, so that planners and agents may try
actions in the sandbox that they may not apply to real data.

ACO has the act or advice mode and risk tiers, and simulated and real data use the same rules.

**Take:** when collection from real equipment begins, make "simulated or real" a condition that runbooks
and the mode can depend on. For example, T2 actions run without approval only in simulation.

### 7 Status of what the catalogue defines

Every Palantir type, property, link and action has a status. Active ones cannot be deleted or renamed.
A deprecated one needs a reason, a deadline and optionally a replacement. A status change spreads to
related parts.

ACO's catalogue is changed by editing files, and renames need database upgrades. The renaming of the
airport view to the business view on 2026-12-16 is an example.

**Take:** not now. Later, mark runbooks and scenarios as deprecated with a replacement, rather than
deleting them, because old runs and reviews refer to them.

## Not taken

- **Datasets, pipelines and the Ontology Manager:** ACO's data is one SQLite file with a schema in code
  and a catalogue of JSON files.
- **Global branching and merging scenarios into live data:** simulation runs are not merged into
  anything.
- **Markings and row-level security:** ACO has three roles and document read levels, enough for one
  operations centre.
- **Versioned function deployments:** ACO is one program with one version.
- **Running agent actions automatically:** Palantir allows it per action. ACO keeps the rule that the
  LLM only suggests.

## Sources

- [Ontology overview](https://www.palantir.com/docs/foundry/ontology/overview/)
- [Core concepts](https://www.palantir.com/docs/foundry/ontology/core-concepts/)
- [Link types](https://www.palantir.com/docs/foundry/object-link-types/link-types-overview/)
- [Interfaces](https://www.palantir.com/docs/foundry/interfaces/interface-overview/)
- [Action types](https://www.palantir.com/docs/foundry/action-types/overview/)
- [Submission criteria](https://www.palantir.com/docs/foundry/action-types/submission-criteria/)
- [Action log](https://www.palantir.com/docs/foundry/action-types/action-log/)
- [Function-backed actions](https://www.palantir.com/docs/foundry/action-types/function-actions-getting-started/)
- [Statuses](https://www.palantir.com/docs/foundry/object-link-types/metadata-statuses)
- [Ontology scenarios](https://www.palantir.com/docs/foundry/ontology/overview-ontology-scenario)
- [AIP Agent Studio tools](https://www.palantir.com/docs/foundry/agent-studio/tools)
- [AIP Logic FAQ](https://www.palantir.com/docs/foundry/logic/faq)
- [AIP architecture](https://www.palantir.com/docs/foundry/architecture-center/aip-architecture)
