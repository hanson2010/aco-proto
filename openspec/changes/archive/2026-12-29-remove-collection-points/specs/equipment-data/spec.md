## MODIFIED Requirements

### Requirement: Lost connection
The system SHALL keep readings that cannot be stored for up to 72 hours while the connection is lost, and add them with their
original times afterwards.

#### Scenario: Connection returns
- **WHEN** the connection returns after 2 hours
- **THEN** the readings of those 2 hours are added once each, with their original times and marked as late
