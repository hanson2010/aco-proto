## ADDED Requirements

### Requirement: Business view of the overview
The business view of the overview SHALL show the airport services, then the plan colored by services, then the chart
"Gates and passengers": the flights at each gate and below them, on the same time, a bar of the passengers departing
and arriving in each quarter hour, with their figures and the total. The services without readings in the run SHALL always be shown, after the others, under a line that counts them.

#### Scenario: Services without readings
- **WHEN** 3 airport services have no readings in the run
- **THEN** the business view shows "3 services without readings in this run" with the 3 services below it, unfolded

#### Scenario: Passengers below the gate chart
- **WHEN** the gate chart shows six hours
- **THEN** below the gates there are 24 bars, one for each quarter hour, stacking departing and arriving passengers, each with its figure and the total above the bar

### Requirement: Plan colored by services
On the plan of the business view, equipment SHALL show the state of the services it serves only where a service in trouble
is hurt through it; the rest of what serves that service SHALL show normal.

#### Scenario: One side of the fence
- **WHEN** perimeter protection is at risk because the north fence controller stopped sending
- **THEN** the business view shows the north fence sections at risk and the other sections normal

### Requirement: Explained services and incidents
In the business view each incident SHALL name its cause, and each service SHALL name the incidents that put it at risk or
make it fail, with their causes in its tip. A service without readings in the run SHALL say that it is not measured,
not show its whole allowance as left.

#### Scenario: Service at risk
- **WHEN** incident 11, caused by the east pier distribution switch, puts the east pier flight displays at risk
- **THEN** the incident says "Cause: Distribution switch east pier" and the service says "Incident 11"
