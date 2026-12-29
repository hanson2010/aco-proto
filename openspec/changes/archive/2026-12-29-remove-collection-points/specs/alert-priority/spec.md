## MODIFIED Requirements

### Requirement: One alert for a failed connection
The system SHALL raise one alert for a failed connection and not one for each resource behind it: on the controller when only
what it answers for is silent, and on the switch that connects ACO when nothing read through measuring points arrives any more.

#### Scenario: Controller stops answering
- **WHEN** a controller of 12 conveyors stops answering while others still answer
- **THEN** one alert names the controller, and the 12 conveyors are shown as unknown

#### Scenario: Nothing answers
- **WHEN** no controller answers any more
- **THEN** one alert names the switch that connects ACO, and the overview says to check the connection there
