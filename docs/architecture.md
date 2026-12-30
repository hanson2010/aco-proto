# Architecture

Follows the [architecture of Ongrid](https://ongrid.cloud/docs/get-started/architecture) where it fits
(read 2026-12-12). Only ideas are used, no code, because Ongrid is licensed under AGPL-3.0.

## Layers

| Layer | Ongrid | ACO |
|---|---|---|
| 1 Collection | An edge agent with plugins on every host | ACO reads simulated equipment and IT components over eleven protocols; in most scenarios the simulation supplies IT data directly |
| 2 Data | Prometheus, Loki, Tempo, MySQL | One SQLite file |
| 3 Intelligence | LLM agents with tools | Rules; learned warnings and an optional LLM add to them |
| 4 Alerts | Rules and chat channels | Incidents; priorities and simulated notifications |
| 5 Action and learning | Part of the agent, with approval | Own layer: risk, approval, rehearsal, check, undo, review |

## One program, separate areas

ACO is one Python program. Each area has its own folder and its own database tables. Areas call each
other as functions, not over a network.

| Area | Content | Changes in `openspec/changes/` |
|---|---|---|
| `graph` | Resources, relations, impact and causes | `add-resource-graph` |
| `signals` | Metrics, logs, traces, changes, flights, passengers, model of the cooling plant and the load of its circuits | `add-incident-detection`, `add-flight-context`, `add-passenger-flow`, `add-cooling-advice` |
| `collection` | Measuring points, protocols | `add-equipment-monitoring`, `add-collection-protocols` |
| `incidents` | Alerts, grouping, causes, priority, safety limits, reserve power, fire alarm state, affected flights, power advice, flight peaks, condition and wear, learned warnings, repair advice, failure signs, reference cases | `add-incident-detection`, `add-operations-priorities`, `add-equipment-monitoring`, `add-failure-knowledge`, `add-equipment-scenarios`, `add-safety-critical-scenarios`, `add-passenger-flow`, `add-flight-peak-scenario`, `add-learned-trends` |
| `actions` | Runbooks, risk, approval, execution, standby lines, goals, fire alarm block, inspections, cooling advice | `add-governed-recovery`, `add-operations-priorities`, `add-equipment-scenarios`, `add-safety-critical-scenarios`, `add-cooling-advice` |
| `reviews` | Reviews, preventive records, figures over several runs, comparison of runs | `add-governed-recovery`, `add-improvement-figures` |
| `assistant` | LLM support with checks of every answer, documents, knowledge search | `add-assisted-analysis` |
| `web` | Web interface: pages, active run, HTML export | `add-operator-views` |
| `people` | People, roles, rights, choices, messages | `add-operations-priorities` |
| `simulation` | Simulated airport, faults, scenarios, learning runs | `add-incident-detection`, `add-learned-trends` and the scenario changes |

`aco/pkg` holds what all areas share: languages, refusals, settings and database access.

## Inside an area

```
commands.py   reads input and shows results
   ↓
service.py    the only file that other areas may use
   ↓
rules         checks, loading, queries, decisions
   ↓
store.py      database tables
```

Areas use each other in one direction: `people` ← `graph` ← `signals` ← `collection` ← `incidents` ←
`actions` ← `simulation` ← `reviews` ← `assistant` ← `web`. The analysis and the actions can therefore not see the expected answer of a
scenario. `people` comes first, because every area asks it for rights.

Each file may use only files below it and `aco/pkg`. `aco/pkg` uses no area. `aco/__main__.py` puts the
parts together, and `aco/reset.py` empties the tables of runs in all areas. `tests/test_architecture.py` fails when an import breaks these rules.

## Data path and action path

As in Ongrid, readings and actions use separate paths.

- **Data path:** ACO asks controllers for readings. The protocols can only read, and
  anything else is refused and recorded before it is sent.
- **Action path:** approved actions go only to the simulation, which hands `actions` the three functions to check,
  rehearse and carry out a step. There is no path to real equipment, and none at all for safety-critical
  resources.
- **Web:** `web` answers only this computer. Its pages run the same commands as the command line, with the same checks of
  rights, and hold no rules of their own.
- **LLM:** `assistant` offers the model only functions that read. What it suggests goes through the same request, risk check
  and approval as a suggestion by a person. In act mode `web` asks it beside the run (`helper.py`), so that a run never waits for it.

## Not taken from Ongrid

| Part | Reason |
|---|---|
| Two-way tunnel and its broker | ACO must not be able to send commands through the collection path |
| Remote shell and commands on hosts | All actions run in the simulation, from checked runbooks |
| Containers for metrics, logs, traces and dashboards | The prototype uses SQLite; measure before adding more |
| LLM at the center of the analysis | Rules give repeatable results; the LLM only suggests |
| Separate folders and interfaces for every layer | Single files are enough for areas of this size |
