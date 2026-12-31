# Scenarios

All scenarios are simulated. IT scenarios do not cover departure control (including check-in) or
security screening.

| ID | Domain | Fault | What it proves | Highest tier | Batch |
|---|---|---|---|---|---|
| IT-1 | IT | A wrong database setting slows the flight information services | 12 alerts become one incident; the change is undone | T2 | 1 |
| IT-2 | IT | A flight peak overloads the same services | No needless undo when nothing was changed | Advice | 1 |
| IT-3 | IT | The flight data feed stalls while all servers look healthy | Old data is detected without any error | T2 | 2 |
| IT-4 | IT | A network switch in one pier fails | Silent devices are unknown, not failed; one cause for many | T2 | 2 |
| IT-5 | IT | The login of the passenger Wi-Fi hangs late in the evening | ACO recovers a less important service without anybody | T1 | Added later |
| MEC-1 | MEC | A baggage conveyor bearing wears out over 7 days | A slow decline is found before the failure, and the standby line takes over before the worn one stops | T2 | 3 |
| MEC-2 | MEC | An escalator drive chain wears and the handrail falls behind the steps | The failure-mode method also fits a second kind of equipment | T3 | 3 |
| MEC-3 | MEC | Airfield lighting insulation slowly declines | Safety-critical: inspection time suggested between flights | T3 | 4 |
| MEC-4 | MEC | A boarding bridge interlock fails | Safety-critical: gate change and work order advised | T3 | 4 |
| MEC-5 | MEC | A chiller loses efficiency on a busy day | Comfort is kept while energy use is reduced | T2 | 5 |
| MEC-6 | MEC | A fire alarm in the baggage hall while a conveyor change waits for approval | A fire alarm goes before everything ACO proposes | T2, withdrawn | 4 |
| X-1 | Both | A voltage dip affects baggage, cooling and a server room | One power event explains alerts in both domains | T3 | 4 |
| X-2 | Both | A flight peak strains flight information, cooling and power | Too little capacity is told apart from a fault, also when a faulty change is hidden in the peak | T2 | 5 |
| X-3 | Both | A UPS battery overheats, then a fire alarm follows in the server room | The heat is reported hours before the alarm and shown as its possible cause | T3 | 4 |
| PWR-1 | MEC | Temporary cooling units overload the power circuit of the east pier | An overload is told apart from a fault; people reduce the load before the breaker trips | T3 | Added later |
| SEC-1 | MEC | A fence section reports an intrusion at night | A reported event is neither a fault nor a fire alarm; people check and decide | T3 | Added later |
| SEC-2 | MEC | A fence controller fails | Sections that nobody watches are unknown, not normal | T3 | Added later |
| SEC-3 | MEC | A staff door to the airside stays open | Safety-critical: a person closes and checks it | T3 | Added later |
| SEC-4 | Both | A wrong access control setting slows all staff doors | One IT change explains slow equipment; the change is undone, no door is operated | T2 | Added later |
| SEC-5 | IT | A camera at the fence goes offline | People watch the area until the camera works again; ACO reads only its state, no pictures | T3 | Added later |
| ROOM-1 | MEC | The cooling of a server room fails | The heat is reported at 27 °C, before the safety limit of 35 °C | T3 | Added later |
| LGT-1 | MEC | Light circuits fail in the departures hall | A local lighting fault is told apart from a fault of the building control system | T3 | Added later |
| LGT-2 | Both | A wrong schedule darkens the terminal in the evening | One setting explains dark areas in the whole terminal; the change is undone | T2 | Added later |
| OPS-1 | IT | The operations overview of the APOC no longer takes in data | Old data is detected while all servers look healthy | T2 | Added later |
| OPS-2 | Both | Terminal lighting, a door and the runway edge lights have a problem within ten minutes | Unrelated problems stay separate incidents, ordered by priority | T3 | Added later |

`catalogue/scenarios/` contains IT-5 as `wifi-login-hangs`, SEC-2 to SEC-4 as `fence-silent`, `door-open` and `access-slow`; SEC-1, the intrusion, has
a scenario only in the tests. It also contains LGT-1
and LGT-2 as `terminal-lights-circuits` and `terminal-lights-schedule`, and OPS-1 and OPS-2 as `apoc-old-data` and
`apoc-three-problems`, PWR-1 as `circuit-overload`, SEC-5 as `camera-offline` and ROOM-1 as `server-room-heat`.

`catalogue/scenarios/` also contains MEC-1 as `conveyor-wear`, MEC-2 as `escalator-chain`, MEC-3 as
`lighting-insulation`, MEC-4 as `bridge-interlock`, MEC-5 as `chiller-wear` (the wear) and `cooling-day` (the saving), MEC-6 as `fire-alarm`, X-1 as `voltage-dip`, X-2 as
`flight-peak`, `flight-peak-change` and `flight-peak-unrelated`, and X-3 as
`ups-battery-hot`. Five more equipment
scenarios show similar faults and special cases: a loose belt, a jammed object, a worn conveyor without a ready
standby line, a vibration that jumps once without wear, and a handrail beyond its safety limit.

MEC-2, MEC-6 and X-3 are new. For MEC-2: the overview lists escalators but has no scenario for them. IT-3 and IT-4 are based
on faults named in the overview.
