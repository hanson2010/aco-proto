# Design

## Context

ACO stores its data in SQLite and builds its own parts. Outside projects are a source of ideas, as
the Palantir Ontology was in `docs/research/palantir-ontology.md`.

## Goals / Non-Goals

**Goals:**
- For each project, the ideas that ACO lacks, each with what the project does, what ACO does today
  and what ACO could take.

**Non-Goals:**
- Running, installing or linking the projects, copying their code, or trials of other surveyed
  projects.

## Decisions

### Only what the files show
Each lesson rests on a source file or design document named in the note, read at a stated commit.
What ACO does today is checked in ACO's code and specs, so that no lesson repeats something ACO
already has.

### Each project is read for its strongest part

| Project | Read for |
|---|---|
| Keep | Alert deduplication, grouping rules, maintenance windows, notifications |
| ProtoForge | Fault types, fault spreading, data quality, repeatability of scenarios |
| Industrial-AIOps | Cause ranking, learning from confirmed causes, shift brief, readiness |

### Same form as the Palantir note
A table of lessons with value and effort, one section per lesson, what is not taken, and sources.

## Risks / Trade-offs

- [Design documents can describe more than the code does] → Lessons are ideas for ACO, not claims
  that the project works as described.
