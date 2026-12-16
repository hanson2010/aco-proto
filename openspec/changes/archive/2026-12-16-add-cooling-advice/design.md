# Design

## Context

Three chillers of 3,500 kW cool the terminal, a fourth is on standby. ACO has no temperatures, no outside weather and no
energy readings yet. The user decided: ACO proposes settings every 30 to 60 minutes, an admin approves, and the
equipment's controllers handle everything that is fast.

Figures marked "trial" were calculated on 2026-12-13 with a simple model of the plant. Its values are assumptions, so
the figures show where a saving is possible, not how large it is at a real airport.

## Goals / Non-Goals

**Goals:**
- Propose the chilled water temperature that needs the least energy and keeps every occupied area comfortable.
- Show afterwards what the change saved, as an estimate, and whether comfort was kept.
- Tell a chiller that wears from a hot and busy day.

**Non-Goals:**
- Control within minutes, a model of every air handling unit, or the cooling of server rooms.
- Changing settings of real equipment.

## Decisions

### One setting
ACO proposes only the chilled water temperature of the plant. Warmer water makes chillers more efficient, but fans have
to move more air. So there is a best value, which depends on weather and people:

| Situation (trial) | Cooling needed | Best water temperature | Saving compared with 7 °C |
|---|---|---|---|
| Night, few people | 1,500 kW | 12 °C, the highest allowed | 11% |
| Normal | 4,000 kW | 9 °C | 1.4% |
| Busy and hot, 35 °C | 7,500 kW | 6 °C, the lowest tried | 1.2% |
| Hottest peak, 37 °C | 8,800 kW | 6 °C, the lowest tried | 2.3% |

The trial looked only at energy, not at comfort.

**The saving is mainly at night and at quiet times.** A proposal is therefore made only if the expected saving is at least
3%, or if an area would otherwise leave its comfort range. This also keeps the number of approvals low.

### New readings

| Resource | Metrics | Every |
|---|---|---|
| Air handling unit | Air temperature, humidity and CO₂ of its area; fan energy | 5 min |
| Chiller | Electric power, cooling power, water temperature | 5 min |
| Cooling plant controller | Present setting, outside temperature | 5 min |

They are read through measuring points. Connections still can only read; an approved setting goes only to the simulation.

### Model
A simple energy balance for each area: outside temperature, people from `add-passenger-flow`, a base load, and the cooling
that the fans can bring at a water temperature. Its values are in `catalogue/cooling.json`, each marked as an assumption.
ACO calculates every whole degree in the allowed range for the next interval and takes the best one that keeps comfort.

The simulated airport uses its own values, which differ from those of ACO by up to 10%. Otherwise the check after a change
would prove nothing.

### Comfort
| Value | Range of an occupied area (assumption) |
|---|---|
| Temperature | 22 to 26 °C |
| Relative humidity | 40 to 65% |
| CO₂ | At most 1,000 ppm |

An area is occupied if its count or forecast is above 10 people, or if its count is unknown.

### Approval
Each proposal is a T2 action with the existing risk, approval, rehearsal, check and undo.

| Case | ACO |
|---|---|
| Nobody approves within 60 minutes | The proposal expires. It creates no work order, unlike other actions |
| An occupied area leaves its range during the check of 60 minutes | Restores the earlier setting and shows why |
| The setting is outside the range of the equipment | Refuses it before anybody is asked |
| Passenger data or the flight plan is old | Makes no proposal to save energy |
| An open incident concerns the cooling plant | Makes no proposal to save energy |
| Fire alarm in an area of the plant | Follows the existing rule of fire alarms |

A proposal belongs to no incident. Its rehearsal is a calculation with ACO's own model, not a copy of the simulation, because
the simulation would already know the result. In mode `advice`, `cooling` shows what ACO would propose, and no proposal is
made. A warmer setting that took an area out of its range is not proposed again for 24 hours.

A new field `highest_water_temp_c` (12 °C) joins `lowest_water_temp_c` in the description of a chiller.

### Energy result
After 60 minutes ACO compares the energy used with what its model expects for the earlier setting under the same weather and
people. The model is first scaled to the readings of up to 4 hours before the change: the earlier half gives the scale,
the later half gives the error. ACO shows the saving as an estimate, with this error. If the saving
is smaller than this error, it says that no saving can be shown.

### Worn chiller
The metric is electric power for each kW of cooling. Its normal value depends on load, outside temperature and water
temperature. The existing wear rules know one such influence, so ACO first removes the expected effect of weather and water
with its model and then uses the existing rules.

The incident shows how much of the additional energy comes from people, from weather and from the chiller itself.
`chiller-wear` lasts 7 days and ends with a hot and busy day. `hot-day` is the same week with a healthy chiller.

### Commands

| Command | Does |
|---|---|
| `cooling` | Shows the present setting, comfort of each area, energy and the next proposal |
| `cooling --results` | Shows earlier changes with saving and comfort |

Proposals are approved and rejected with the existing commands.

### Place in the program

| Part | Place |
|---|---|
| Readings and points | Files in `catalogue` |
| Model, corrected efficiency and its shares | `signals` (`cooling.py`), because the simulation and the actions both use the model |
| Incident of the worn chiller, display of the shares | `incidents` |
| Proposals, approval, check, energy result | `actions` (`cooling.py`) |
| Simulated plant, areas and weather | `simulation` |

## Checks

| Check | Extent |
|---|---|
| While building | Tests of the changed areas |
| `chiller-wear`, `hot-day` | 3 seeds |
| One day with approved proposals: comfort and energy compared with the same day without them | 3 seeds |
| `conveyor-wear`, IT scenarios | 2 and 3 seeds, unchanged |
| Full test suite | Once, at the end |

Results of 2026-12-13. The saving is that of the simulation, whose values are assumptions:

| Check | Result |
|---|---|
| `cooling-day` (new, one day), one approved proposal at 01:00, 7 → 12 °C | 5.8 to 6.0% less energy in the day than without it, 3 of 3 seeds |
| Comfort on that day | 100% of the readings in range, highest humidity 63.3% |
| Estimate of ACO for the first hour after the change | 11.6 to 14.2%; in the simulation it was 10.7 to 10.9% |
| `chiller-wear` | One incident on day 4, named `chiller-fouled`, 3 of 3 seeds |
| `hot-day` | No incident, 3 of 3 seeds |
| `conveyor-wear`, IT scenarios, `voltage-dip` | Unchanged with 2, 3 and 5 seeds |
| Slowest step | 0.2 s in the cooling scenarios |
| Full test suite | 473 tests. In the last run 472 passed; the expectation of the other one was corrected and passed in the next full run |

## Risks / Trade-offs

- [The saving at normal load is too small to prove] → ACO makes no proposal there.
- [An admin is asked at night] → The proposal can be left to expire; nothing happens then.
- [The model is simple] → Its error is shown next to every result.
- [The simulation and ACO share the same idea of physics] → They use different values. Real readings are needed before the
  figures mean anything for a real airport.
