# Proposal

## Why

ACO reads MEC equipment over Modbus TCP and BACnet/IP, but receives IT data directly from the simulation. Real IT components
and much MEC equipment speak other protocols. ACO must be able to read them, and to cope with their faults.

## What Changes

- Read OPC UA, SNMP, IPMI, Redfish, Prometheus and OpenMetrics, JDBC (PostgreSQL), HTTPS/REST and MQTT, and receive OTLP.
- Simulate a device or service for each of them, with faults of the interface itself.
- Turn counters into rates.
- Keep the quality that a controller states for a value.
- Add scenarios that read IT and MEC over these protocols.

## Capabilities

### New Capabilities
- `collection-protocols`: further protocols, counters, faults of interfaces

### Modified Capabilities

None.

## Impact

- **Depends on:** `add-equipment-monitoring`.
- **Dependencies:** none; only the standard library of Python.
- **Sample airport:** a collection point for the server rooms, and the two UPS are read over SNMP instead of the power monitor.
- **Safety:** every protocol can only read, and only addresses of this computer are accepted.
