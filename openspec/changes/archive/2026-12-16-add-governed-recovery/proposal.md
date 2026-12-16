# Proposal

## Why

Finding the cause does not restore service, and an action that is never checked or learned from
does not improve operations. This change closes the loop for the first fault, under strict limits.

## What Changes

- Propose an action from a matching runbook, with its risk tier and the resources it affects.
- Rehearse the action first, and start in a mode that only gives advice.
- Run an action only after the required approval, and only in the simulator.
- Stop the clock of a run while an action waits for a person.
- Check the result after a waiting period, and undo the action if the fault remains.
- Create work orders where automatic action is not allowed.
- Produce a review with the impact, an improvement list and preventive records that fit the cause.

## Capabilities

### New Capabilities
- `action-governance`: runbook proposals, risk tiers, approval, execution, verification, undo and audit
- `incident-review`: incident timeline, response times, impact, preventive records and export

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-resource-graph` and `add-incident-detection`.
- **Reuse:** Rundeck and Ansible run jobs on real systems, which this simulated version does not
  need. Kubernaut's approval and effectiveness checks and arthur-airport's decision history are
  design references. Industrial-AIOps has similar controls for industrial devices and is tried
  before the baggage scenario.
- **Dependencies:** none.
- **Safety:** there is no connection to real equipment.
