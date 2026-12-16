# Design

## Context

Everything that this scenario needs exists separately: an overload of the flight information services (`load-peak`), a
forecast of people, crowding advice and a model of the cooling plant. Missing are the load of a power supply, the link
between these findings, and a fault that is hidden in the peak.

Figures marked "trial" were measured on 2026-12-13.

## Goals / Non-Goals

**Goals:**
- Show that one flight peak explains the overload, the crowding and the rising power together.
- Warn before a supply exceeds its limit.
- Find a faulty change although the peak also explains part of the signs.

**Non-Goals:**
- A model of the whole power network. Only the circuit of two chillers is calculated.
- Switching loads off. ACO only advises.

## Decisions

### Incident or advice
Crowding already gives advice, because nothing is broken. The same rule is used here:

| Finding | ACO shows |
|---|---|
| The flight information services are overloaded | Incident, as today |
| A pier becomes crowded | Advice, as today |
| A circuit is expected to exceed its limit | Advice and one message to admins and users |
| A circuit exceeds its limit | Incident, because its protection can switch it off |

The spec speaks of cooling and power incidents. The user agreed to change it to "incidents and advice".

### Link to the peak
A finding is linked to the flight peak if both are true:

- the flight load is "peak" at its first sign, or a crowding is expected at that time;
- it is an overload, a crowding or a power limit, not a failure.

Each linked finding shows "Flight peak since …" and the other linked findings. They stay separate, because
different teams act on them. The link gives no points to a possible cause.

### Power limit ahead
The circuit `chillers-1` supplies chillers 1 and 2. A new metric `load_share` gives its load as a share of its limit.

The sample circuit had 1,250 A (779 kW), but its two chillers alone are rated at 1,240 kW. This was an error of the sample.
The user agreed to 2,000 A (1,247 kW). While building, it turned out that the circuit also supplies the pumps and cooling
towers of both chillers, together 1,510 kW. Both chiller circuits therefore have **2,500 A (1,559 kW)**. The load comes near
the limit only on a hot and crowded day.

ACO calculates the load of the next 60 minutes every 5 minutes: people from the flight plan, the outside temperature with its
change during the last hour, and the model of the cooling plant, scaled to the present load. The first value above 95%
gives the advice. It names:

- the circuit, the expected time and the highest share;
- the loads on it that are not safety-critical, the largest first;
- possible measures from a file: start the chiller on the other circuit, or set warmer water if comfort allows it.

The advice ends when the expected load has stayed at 95% or below for 60 minutes, the length of the forecast. With
15 minutes, 4 of 10 runs gave two messages in one afternoon.

Without up-to-date flight data there is no forecast, only the present load.

### Fault hidden in the peak
Trial: a faulty change of the flight information database together with the overload, 3 seeds each.

| The peak begins | Today's result |
|---|---|
| 5 minutes before the fault | Only the overload is named. The change is not mentioned |
| With the fault | The database is named, but as "overloaded"; ACO proposes no undo |
| 3 minutes after the fault | The undo is proposed, then withdrawn when the peak begins |

Nothing harmful happens, but people lose the important hint. Two rules are added:

1. **A changed resource is not only overloaded.** If the first cause was itself changed within the look-back time and
   before its first sign, it counts as "degraded". The high demand is shown as a further circumstance. The undo is
   proposed, and an admin still decides.
2. **A second cause gets its own incident.** It is opened if, while an incident is open, a resource shows signs that the
   first cause cannot explain through any path, and this resource was itself changed shortly before.

A change of a resource without a path to the affected ones is still never named as the trigger.

### Scenarios

| Scenario | Content |
|---|---|
| `flight-peak` | 150 minutes from 12:00, 34 °C at most; the six additional departures of `crowded-pier`; overload of the flight information services |
| `flight-peak-change` | The same with the faulty change of the database, 5 minutes after the overload began |
| `flight-peak-unrelated` | The same as the first with a harmless change of the escalator controller |

### Advice in both views
The airport view shows measures on gates and staff, from the crowding advice. The technical view shows capacity:
`add-capacity` for the services and the measures for the circuit. Each shows its reason.
The command `supplies` shows the present and expected load of each circuit with its advice.

### Place in the program

| Part | Place |
|---|---|
| Expected load of a circuit | `signals` (`cooling.py`) |
| Link to the peak, advice on power, the two rules | `incidents` |
| Simulated load of the circuits | `simulation` |

## Checks

| Check | Extent |
|---|---|
| While building | Tests of the changed areas |
| The three scenarios | 5 seeds |
| All IT scenarios, because the analysis changes | 5 seeds, unchanged |
| `voltage-dip`, `conveyor-wear`, `hot-day` | 3, 2 and 1 seeds, unchanged |
| Full test suite | Once, at the end |

Results of 2026-12-13:

| Check | Result |
|---|---|
| `flight-peak`, `flight-peak-unrelated` | One incident (overload, no recorded change), no undo and no restart, 5 of 5 seeds each |
| `flight-peak-change` | A second incident names the database and the change; the undo is verified, 5 of 5 seeds |
| Advice on the circuit | One in each run. Expected 96.2 to 98.8%; the highest load during the scenario was 92.6 to 94.2% |
| The same day, 2 °C hotter | Warning first, then one incident on the circuit when it exceeds its limit |
| IT scenarios | Unchanged, 5 seeds |
| `voltage-dip`, `conveyor-wear`, `hot-day` | As expected, 3, 2 and 1 seeds |
| Slowest step | 0.17 s in the new scenarios |
| Full test suite | 483 tests passed in 437 s |

## Risks / Trade-offs

- [The first new rule could blame a harmless change made on the overloaded resource] → It stays a proposal; the incident shows
  the high demand next to the change, and an admin decides.
- [The second new rule could split one fault into two incidents] → Only for a resource that was changed and has no path from
  the first cause.
- [The expected load is too high by a few percentage points] → The warning comes rather too early than too late.
- [The outside temperature can change faster than in the last hour] → The advice appears again if the limit is expected later.
- [95%, 2,500 A and the measures are assumptions] → They are in files and marked as such.
