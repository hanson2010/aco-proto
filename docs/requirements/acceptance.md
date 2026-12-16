# Acceptance

The prototype is accepted when every check below passes in one walk-through on simulated data.

## Questions the prototype answers

| Question | Capabilities |
|---|---|
| Can we see IT and equipment, their relations and changes? | `resource-graph`, `operator-views` |
| Can we collect data of both domains in one form? | `event-intake`, `equipment-data`, `flight-data`, `passenger-flow` |
| Can we tell the real cause from the loudest resource? | `incident-correlation`, `failure-modes`, `assisted-analysis` |
| Can we turn many alerts into one incident with evidence? | `incident-correlation`, `alert-priority` |
| Can we act under control and check the result? | `action-governance`, `action-risk`, `roles-and-access` |
| Does each fault improve operations? | `incident-review`, `improvement-figures`, `learned-trends`, `knowledge-search` |

## Checks

- [x] Every scenario in [scenarios.md](scenarios.md) can be repeated and gives its expected result. `python tools/acceptance.py`
  runs all of them: 43 of 43 on 2026-12-16.
- [ ] 300 resources and 1,500 measuring points are shown in one overview, and impact queries give the correct paths.
- [ ] The configuration fault gives one incident from 12 alerts, with evidence from metrics, logs, relations and changes.
- [ ] A cause below the confidence limit waits for a person, and an unsupported one is shown as unknown.
- [ ] Repeated alerts are combined, and each notified person gets one message for the configuration fault.
- [ ] Every proposed action shows its tier, risk, affected resources and rehearsal result.
- [ ] No T3 action runs, whoever or whatever asks for it.
- [ ] An action without the expected result is undone and escalated.
- [ ] Every review gives its impact, follow-up work and fitting preventive records, and can be exported.
- [ ] The whole walk-through works in Chinese and in English, with no untranslated text.
- [ ] A new equipment system is added by description only.
- [ ] Two runs with different settings can be compared.
- [ ] Learned advice and the LLM are measured against the rules, and all other checks pass with both switched off.

## Risks and how the requirements meet them

| Risk | Met by |
|---|---|
| Wrong relations lead to wrong causes | Confirmation, conflicts, regular checks and history in `resource-graph` |
| The LLM invents facts | Sources, read access and drafts in `assisted-analysis` |
| Clocks or units differ | Quarantine in `event-intake`, point tables in `equipment-data` |
| An automatic action makes a fault worse | Limits, rehearsal, undo and advice-only mode in `action-governance`; `action-risk` |
| A command reaches safety-critical equipment | T3 in `action-governance`, read-only connection in `equipment-data` |
| Learned advice fails on real equipment | Comparison, unknown conditions and shown origin in `learned-trends` |
| The prototype does not fit a real airport | Figures marked as simulated; standards listed in [standards-and-sources.md](standards-and-sources.md) |
