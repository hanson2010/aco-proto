# Proposal

## Why

ACO reads the simulated airport over eleven protocols, but the web pages do not show where a reading comes from. A person
who wants to learn how a value travels from a controller to ACO has to read `docs/protocols.md` and the files in
`catalogue/points/`, or watch the network with a packet tool.

## What Changes

- The collection point keeps, for each run, the last exchange with each controller: the question it sent, the answer,
  and the readings it made of them. Logins in the bytes are hidden before they are kept.
- The help page gets a topic "Data sources" in the model group, with text only: how a reading reaches ACO in four steps,
  and each protocol (what speaks it, how a question and an answer look, how a point is addressed).
- The maintenance page gets a card "Data sources", the last of its left column: the loaded measuring-point files by
  protocol, with the last exchange of each in the run shown. Help stays static; what changes with runs is on the
  maintenance page.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `help`: a topic about the data sources.
- `operator-views`: the card of data sources on the maintenance page.
- `collection-protocols`: the last exchange with each controller is kept.

## Impact

- **Database:** the collection area gets a table for the last exchanges of each run (version 3; version 2 had one
  exchange for each file and was used only before this change was finished).
- **Web:** the maintenance view also returns the measuring-point files and their last exchanges in the run.
- **Speed:** one write for each step of a collection point that read something.
