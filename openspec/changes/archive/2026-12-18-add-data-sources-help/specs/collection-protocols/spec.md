## ADDED Requirements

### Requirement: Last exchange
The collection point SHALL keep, for each run and measuring-point file, the last question that it sent for readings, the answer,
the time, and the readings made of them with their raw values. Logins SHALL be replaced by as many stars in the kept bytes. Questions and
answers longer than 4 KB SHALL be kept only to that length.

#### Scenario: SNMP community
- **WHEN** a switch is read over SNMP with the community `aco-read`
- **THEN** the kept question shows `********` in place of the community

#### Scenario: Run that reads directly
- **WHEN** a scenario runs without `"through_points": true`
- **THEN** no exchange is kept for it
