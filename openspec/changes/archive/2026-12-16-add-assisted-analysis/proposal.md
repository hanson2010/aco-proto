# Proposal

## Why

Finding a cause and writing a report means reading many logs, documents and past incidents. An LLM
does this quickly, but it can also invent facts. ACO must gain the speed without trusting the LLM.

## What Changes

- Use an LLM for five tasks: cause analysis, questions to the knowledge base, proposing actions,
  learning lessons and writing reports.
- Require every statement to refer to a stored record or document.
- Let the LLM only suggest: it cannot confirm a cause, approve or run an action, or change a record.
- Keep every other function working when no LLM is available.

## Capabilities

### New Capabilities
- `assisted-analysis`: LLM support for causes, actions, lessons and reports, with its limits
- `knowledge-search`: questions answered from documents and past incidents, with sources

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-operations-priorities` and `add-failure-knowledge`.
- **Reuse:** HolmesGPT (cause analysis) and RAGFlow and Dify (document questions) are in the survey
  and are to be compared in the design stage.
- **Dependencies:** none decided. The model, and whether it runs locally, is a design decision that
  needs approval.
