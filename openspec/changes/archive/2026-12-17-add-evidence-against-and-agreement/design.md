# Design

## Context

`aco/incidents/causes.py` ranks up to three candidates from stored records of one window and gives
each its supporting evidence. Resources that are measured and not abnormal are left out in
`_possible` without a trace. `confirm_cause` stores the resource, its kind, the person and the time.
Failure modes from the catalogue already show evidence for, against and missing (`failure-modes`), so
the incident page has a form to follow.

## Goals / Non-Goals

**Goals:**
- A person sees for each candidate what argues against it, and why other resources are not candidates.
- ACO knows how independent its confirmations are.

**Non-Goals:**
- Changing scores, ranking or confidence.
- Refusing or delaying confirmations that agree with the ranking.
- The assistant's judgements (lesson 3 of the Palantir note) and work-order findings as causes
  (lesson 6): separate changes.

## Decisions

### Evidence against comes from records the analysis already reads
Each item refers to stored alerts, like the evidence for. Two kinds:
- **Later than what it would affect:** the candidate became abnormal more than `incident.first_s`
  after a resource that it would affect.
- **Not explained:** alerting resources that the candidate cannot affect through any failure path.

Normal readings are no evidence against a candidate: a measured resource becomes a candidate only when
it alerts. They are the reason for ruling a resource out instead.

Evidence against is shown, not scored. Scoring it would change every scenario's expected result and is
left for a later change once its effect can be measured.

### A resource is ruled out only on positive evidence
A resource is listed as ruled out when the analysis reached it as a possible common cause and its
readings in the window were present, of good quality and normal. A resource with missing or bad
readings is never ruled out; it is simply not listed, as before. This keeps the rule from "failed,
empty and normal results kept apart".

### Agreement is fixed at the moment of confirmation
The confirmation stores `first`, `other` or `outside` against the newest analysis at that time. A later
analysis does not change it. A confirmation made after the LLM suggested another cause is stored the
same way; the suggestion is already recorded on its own.

### The figure needs enough confirmations
The agreement share is shown per period like the other operating figures, traceable to its incidents,
and as not available below the configured number of confirmations. Above the configured share it is
marked as a warning with the text that people may be confirming without checking.

## Risks / Trade-offs

- [More lines on the incident page] → Evidence against is one short line under each candidate;
  ruled-out resources are folded under the candidates. The command line shows at most three ruled-out
  resources and the number of the others.
- [A high agreement share can also mean the ranking is good] → The warning says "check", not "wrong",
  and the figure shows the confirmations behind it.
