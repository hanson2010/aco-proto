## Why

An airport runs devices of one type in many systems: cameras belong to video surveillance, to the perimeter alarm and to security
screening, each often with its own team and contractor. The technical view already groups by type, but ACO does not know which
system a device belongs to. So nobody can see how all cameras do across the systems, or what one system consists of.

## What Changes

- A resource can name its **owning system** (zh-CN: 所属系统), one of a list in the catalogue. Optional; the side panel and `show` name it.
- The card "IT components and MEC equipment" of the technical view can be grouped **by type** (as today, and first) or **by owning
  system**. A system shows its IT components and MEC equipment together.
- The name of a group, plain text today, opens the group in the side panel: a type broken down by system, or a system broken down
  by type, with the number of resources in each state.
- `find --system` lists the resources of a system.
- Sample airport: a system for the IT components and MEC equipment; five more cameras, so that cameras belong to four systems.

Not changed: the business view, the plans, how failures spread and causes are found, priorities, approvals, and the systems that
people choose for their messages (IT, MEC, types or resources).

## Capabilities

### Modified Capabilities
- `resource-graph`: owning system; finding resources by it
- `operator-views`: grouping of the technical view; a group in the side panel
- `safety-critical-scenarios`: cameras of several systems and recorders

## Impact

- `catalogue/systems.json` (new), `catalogue/airport`, `catalogue/points`, `catalogue/plans.json`, all written by
  `tools/make_sample.py`; `aco/graph`, `aco/web`, texts and help in both languages, `docs/data.md`, `docs/guide.md`, tests.
- **Data:** no change of the database schema. The airport and its measuring points have to be loaded again to show systems; without
  that, everything is shown under "No system".
- **Reuse:** BlueKing CMDB, veops CMDB and NetBox in the survey group items by business or tenant. They are whole products with their
  own servers and databases; only the idea is taken: one owner for each item, apart from its dependencies.
- **Dependencies:** none new.
