# Proposal

## Why

Airport equipment reports hundreds of plain readings over several protocols and rarely fails without
warning. ACO must understand those readings and notice a slow decline before a limit is reached.

## What Changes

- Describe measuring points in tables, so that a new equipment system needs no change to ACO's core.
- Read simulated equipment over Modbus TCP and BACnet/IP, without ever writing to it. Baggage conveyors come first.
- Keep readings through a lost connection.
- Detect slow declines, show a condition value and estimate the time left, with its uncertainty.

## Capabilities

### New Capabilities
- `equipment-data`: measuring points, reading equipment, lost connections
- `condition-trends`: slow declines, condition value and remaining time

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-resource-graph` and `add-incident-detection`.
- **Reuse:** none. ProtoForge could simulate the equipment and Industrial-AIOps could read it, but ACO needs
  only a few read functions, which it implements itself. See design.md.
- **Dependencies:** none.
- **Safety:** the connection is read-only and leads only to simulated equipment.
