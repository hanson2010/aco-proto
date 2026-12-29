## Why

The number of people in an area follows from the flights and their passengers, so counters are not needed.

## What Changes

- People counters, their type and metrics, and the application that collected them are gone.
- People per area, the forecast, crowding advice and cooling use an estimate from the flight plan, in every run that has one.
- Queue length, waiting time and the comparison of forecasts with counts are gone.

## Impact

- `catalogue`, `aco/signals`, `aco/incidents`, `aco/simulation`, `aco/web`, texts, docs. The airport has to be loaded again.
- The table of earlier forecasts stays until its rows have passed their period; nothing is written to it.
