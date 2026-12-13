# Scenarios

All scenarios are simulated. IT scenarios do not cover departure control (including check-in) or
security screening.

| ID | Domain | Fault | What it proves | Highest tier | Batch |
|---|---|---|---|---|---|
| IT-1 | IT | A wrong database setting slows the flight information services | 12 alerts become one incident; the change is undone | T2 | 1 |
| IT-2 | IT | A flight peak overloads the same services | No needless undo when nothing was changed | Advice | 1 |
| IT-3 | IT | The flight data feed stalls while all servers look healthy | Old data is detected without any error | T2 | 2 |
| IT-4 | IT | A network switch in one pier fails | Silent devices are unknown, not failed; one cause for many | T2 | 2 |
| MEC-1 | MEC | A baggage conveyor bearing wears out over 7 days | A slow decline is found before the failure, and the standby line takes over before the worn one stops | T2 | 3 |
| MEC-2 | MEC | An escalator drive chain wears and the handrail falls behind the steps | The failure-mode method also fits a second kind of equipment | T3 | 3 |
| MEC-3 | MEC | Airfield lighting insulation slowly declines | Safety-critical: inspection time suggested between flights | T3 | 4 |
| MEC-4 | MEC | A boarding bridge interlock fails | Safety-critical: gate change and work order advised | T3 | 4 |
| MEC-5 | MEC | A chiller loses efficiency on a busy day | Comfort is kept while energy use is reduced | T2 | 5 |
| MEC-6 | MEC | A fire alarm in the baggage hall while a conveyor change waits for approval | A fire alarm goes before everything ACO proposes | T2, withdrawn | 4 |
| X-1 | Both | A voltage dip affects baggage, cooling and a server room | One power event explains alerts in both domains | T3 | 4 |
| X-2 | Both | A flight peak strains flight information, cooling and power | Too little capacity is told apart from a fault, also when a faulty change is hidden in the peak | T2 | 5 |
| X-3 | Both | A UPS battery overheats, then a fire alarm follows in the server room | The heat is reported hours before the alarm and shown as its possible cause | T3 | 4 |

`catalogue/scenarios/` contains MEC-1 as `conveyor-wear`, MEC-2 as `escalator-chain`, MEC-3 as
`lighting-insulation`, MEC-4 as `bridge-interlock`, MEC-5 as `chiller-wear` (the wear) and `cooling-day` (the saving), MEC-6 as `fire-alarm`, X-1 as `voltage-dip`, X-2 as
`flight-peak`, `flight-peak-change` and `flight-peak-unrelated`, and X-3 as
`ups-battery-hot`. Five more equipment
scenarios show similar faults and special cases: a loose belt, a jammed object, a worn conveyor without a ready
standby line, a vibration that jumps once without wear, and a handrail beyond its safety limit.

MEC-2, MEC-6 and X-3 are new. For MEC-2: the overview lists escalators but has no scenario for them. IT-3 and IT-4 are based
on faults named in the overview.
