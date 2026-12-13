# Design

## Context

ACO stores its data in SQLite and adds no third-party software without approval. A candidate
is worth adopting only if it removes more work than its integration and upkeep add.

## Goals / Non-Goals

**Goals:**
- A clear adopt, reference or reject decision for each candidate, backed by what was observed.

**Non-Goals:**
- Performance testing, production hardening, or trials of the other surveyed projects.

## Decisions

### Every candidate must pass the same basic checks
- Runs on this Windows 11 machine.
- Works with SQLite and without a paid service or an LLM key.
- Its licence allows the intended use.
- ACO can send data in and read results out through a documented interface.

### Each candidate has one deciding question

| Candidate | Deciding question | Adopt if |
|---|---|---|
| Keep | Can it notify each person once for an incident that ACO supplies? | One message for each person, with no change to Keep's source |
| ProtoForge | Can it replay a conveyor whose vibration rises slowly over simulated days? | The same scenario file gives the same readings twice |
| Industrial-AIOps | Does it read that conveyor and explain the fault with evidence? | The explanation names the conveyor and the readings used |

Root-cause ranking is not asked of Keep, because its documentation does not offer it. ACO
builds that part whatever the result.

### Adopted projects stay separate programs
ACO would call them through their interfaces rather than copy their code. This keeps licences
and upgrades apart. The alternative, copying selected modules, was rejected because ACO would
then have to maintain them.

## Risks / Trade-offs

- [Industrial-AIOps is new and has a single main author] → Adopt only behind an interface
  that a small ACO reader could replace.
- [Keep brings several containers for one function] → Count that cost in the decision, even
  if the trial passes.
