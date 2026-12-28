## ADDED Requirements

### Requirement: Least time for confirming a cause
The system SHALL count at least the least time of an approval for a cause that was confirmed after the run stopped for it.

#### Scenario: Confirmed while the clock stood still
- **WHEN** a person confirms the cause at the simulated time at which the run stopped
- **THEN** the time to recover is 3 minutes longer than in simulated time
