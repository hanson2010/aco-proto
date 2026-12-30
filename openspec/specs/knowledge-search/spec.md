# knowledge-search Specification

## Purpose

Answers questions from manuals, runbooks, failure modes and past incidents, always with the source,
so that people find what the organisation already knows.

## Requirements

### Requirement: Answers with sources
The system SHALL answer a question from the knowledge base only with content from its documents
and records, and show the passage used for each part of the answer.

#### Scenario: Known answer
- **WHEN** a user asks how to tell a worn bearing from a loose belt
- **THEN** the answer refers to the failure modes or manual passages it came from

#### Scenario: No answer
- **WHEN** the knowledge base contains nothing about the question
- **THEN** the system says so and gives no answer of its own

#### Scenario: Sources disagree
- **WHEN** two documents give different values
- **THEN** both are shown with their document and date

### Requirement: Managed documents
The system SHALL record the title, version, owner and date of each document, and use only its
current version unless the user asks for an earlier one.

#### Scenario: New version
- **WHEN** a new version of a manual is added
- **THEN** later answers use the new version, and earlier answers still show the version they used

### Requirement: Access by role
The system SHALL use only documents and records that the asking user may see.

#### Scenario: Restricted document
- **WHEN** the only source for an answer is a restricted document
- **THEN** a duty manager is told that no answer is available to this role

### Requirement: Search without an LLM
The system SHALL find documents and records by words when no LLM is available.

#### Scenario: LLM switched off
- **WHEN** a user searches for "handrail"
- **THEN** the matching passages are listed without a written answer
