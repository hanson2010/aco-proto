# Proposal

## Why

The simulated flight plan treats arrivals and departures as unrelated flights, each with its own gate for a short time.
At an airport an aircraft arrives, stays at one gate for its turn, and leaves as another flight; aircraft that land late
stay overnight when the airport is closed at night. The flights chart shows moments instead of where aircraft stand.

## What Changes

- The simulated plan is made of aircraft turns: an arrival, the time at the gate that its size needs, and the departure as
  a linked flight at the same gate. A late arrival delays its departure.
- No movements from 00:00 to 06:00: aircraft whose departure would fall in this time stay overnight and leave in the
  first morning hours.
- Where aircraft stand follows the turns: the plans, the quiet times of gates, and a new gate chart with one row per gate.
  What a flight needs, and so which flights an incident affects, stays as it is.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `flight-data`: aircraft turns, the night closure and the gate chart

## Impact

- **Simulation:** `aco/simulation/flights.py` makes turns; `catalogue/flights.json` names aircraft sizes with their turn
  times and the closed hours.
- **Signals:** `signals_flight` gets the linked flight (database version 6); occupied gates come from the turns.
- **Web interface:** the flights chart shows gates instead of piers and kinds of flights.
- **Tests:** flight numbers, counts and gates of the sample runs change.
