# Proposal

## Why

All results so far exist as records. People need to see the state of the airport at a
glance, follow an incident through the whole loop and pass on a readable report.

## What Changes

- Add one overview of IT and equipment, and a view of each incident from first event to lesson.
- Show failure paths as a diagram.
- Export reviews and reports in a readable form.

## Capabilities

### New Capabilities
- `operator-views`: overview, incident history, failure paths and export

### Modified Capabilities

None.

## Impact

- **Depends on:** all other changes. The views form one web interface, which is built as a whole at the
  end, so that it can show every feature (decision by the user, 2026-12-13).
- **Reuse:** uPlot for charts and Tabler Icons for symbols (see design.md). Grafana is not used.
- **Dependencies:** uPlot and Tabler Icons, both MIT, copied into the repository. No Python package.
- **Scope:** no 3D model of the airport.
