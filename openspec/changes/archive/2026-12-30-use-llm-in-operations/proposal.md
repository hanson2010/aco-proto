## Why

The LLM stood in a corner of the reviews page, and answered only when a person used a command or a button there. People who
decide about a cause or an action did not see what it could add.

## What Changes

- In act mode ACO asks the LLM by itself, beside the run: for a cause that the rules leave to people, and for an action when
  no runbook fits or none helped.
- "Ask ACO" on every page opens an agent in the side panel. What the person looks at and the conversation so far go with a
  question; the records of the run are now sources, not only documents.
- What comes from the LLM has one mark and stands where it is needed: on the page of the incident, beside the decision of the
  supervisor, in what ACO did, and as drafts on the reviews page. The LLM card there is gone.
- The limits stay: it only suggests, every statement names its sources, an admin approves each action that it suggests, and
  everything works without it.

## Capabilities

### Modified Capabilities
- `assisted-analysis`: asked by ACO; agent for questions
- `operator-views`: what the LLM contributes

## Impact

- `aco/assistant` (when to ask, context of a question), `aco/web/helper.py` (new), `aco/web/pages/agent.js` (new), views, texts,
  help, README, `docs/llm.md`, tests.
- **Data sent out:** with an outside LLM, runs in act mode send simulated records without a click. The setting `by_itself`
  limits this to 5 incidents a run; 0 stops it.
- **Reuse:** HolmesGPT is in the survey; it is not used, as ACO already has its own checks of sources and figures.
- **Dependencies:** none new. Two more Tabler icons, already in use (MIT).
