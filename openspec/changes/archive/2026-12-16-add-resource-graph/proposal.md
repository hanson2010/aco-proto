# Proposal

## Why

Every later step needs to know which resources exist and how a failure spreads between them.
The same model must serve IT systems and airport equipment, which no surveyed project offers.

## What Changes

- Add a catalogue of IT and electromechanical resources, loaded from files.
- Add typed relations, each with a fixed direction in which failures spread.
- Add two queries: what a failing resource affects, and what could have caused its failure.
- Show the affected airport services, such as flight displays and gates, next to the technical resources.
- Record owner, location, origin, confidence and history; uncertain entries wait for a person.
- Compare sources that disagree and list entries that need a new check.
- Add a command line to load the catalogue and run the queries.

## Capabilities

### New Capabilities
- `resource-graph`: resources, their relations, and impact and cause queries across both domains

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-localisation`, for all messages.
- **Reuse:** BlueKing CMDB, veops CMDB and NetBox were surveyed. They are full products built
  around IT assets and need their own servers, which is too much for this model. Brick may
  supply HVAC type names later.
- **Dependencies:** none. Uses Python's standard library, which includes SQLite.
- **Code:** first code in the repository.
