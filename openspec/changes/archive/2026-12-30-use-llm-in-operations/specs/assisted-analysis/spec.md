## ADDED Requirements

### Requirement: Asked by ACO
In act mode the system SHALL ask the LLM by itself, beside a run started on the pages, for the cause of an incident that the
rules leave to people, and for an action when no runbook fits or none helped: once for each incident, for a limited number of
incidents in a run, without delaying the run, and recorded as asked by ACO.

#### Scenario: Unknown cause
- **WHEN** the alerts of an incident have settled and the rules find no certain cause
- **THEN** the LLM's cause with its evidence stands beside the calculated one, and a person still has to confirm the cause

#### Scenario: Only advice
- **WHEN** ACO may only advise, or the LLM is switched off
- **THEN** ACO does not ask by itself

#### Scenario: Slow LLM
- **WHEN** the LLM does not answer
- **THEN** the run goes on as without it, and ACO does not ask again about this incident

### Requirement: Agent for questions
The system SHALL offer on every page an agent that answers questions from the records of the run and the documents, with what the
person looks at and the conversation so far as context, and that offers the tasks that fit the page.

#### Scenario: Question about an incident
- **WHEN** a person asks "Why?" on the page of an incident after an earlier question
- **THEN** the records of this incident and the earlier question and answer go with it, and each statement names its sources

#### Scenario: No LLM
- **WHEN** no LLM is connected
- **THEN** the agent says so and lists the passages that it finds
