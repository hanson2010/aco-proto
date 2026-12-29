## Why

Nothing measured the air of the server rooms, and cameras were only named in advice.

## What Changes

- A temperature and humidity sensor in each server room, with scenario `server-room-heat`.
- Nine cameras and their video recorder: ACO reads whether each camera is online and its pictures per second, no pictures. Scenario
  `camera-offline`.
- Types state with `sensor` that they are shown as sensors.

## Impact

- `catalogue`, `aco/graph`, `aco/web`, docs. Airport and measuring points have to be loaded again.
