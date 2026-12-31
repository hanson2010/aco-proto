# Airport systems

Reference for resource types, measuring points, failure modes and runbooks. Targets come from the
overview document and are provisional, except for the 99.95% for IT, which the user confirmed.
"Advice only" means ACO never acts on the system.

Departure control and security screening are out of scope; of security screening, ACO only reads whether its cameras and their recorder work.

| System | What to watch | Typical faults | Interfaces | Possible response | Target |
|---|---|---|---|---|---|
| Flight information and integration (IT) | Success rate and response time of interfaces, waiting messages, running processes, log errors, age of flight data | Wrong configuration, connections used up, hung middleware, message backlog | IT monitoring, airport message service | Undo change, restart, limit load, switch to standby | 99.95% available; flight data under 30 s old |
| Servers, network, databases (IT) | CPU, memory, disk, connections, cache hits, packet loss, account and firewall changes | Resources used up, known vulnerabilities, hostile access | IT monitoring, SNMP, system logs | Planned upgrade, add capacity, block an address | All checked; faults found within 2 min |
| Baggage handling (BHS) | Speed, motor current, vibration, temperature, light-barrier misses, waiting bags, sorting success, fault codes | Bearing wear, belt off-center, loose belt, jam, lost controller connection, wrong sorting | Modbus, OPC UA, MQTT, RFID, cameras | Switch to standby, reduce speed, change sorting route, work order | 99.5% sorted correctly; a line is out for under 5 min |
| Heating, cooling, water (BEMS) | Chilled water temperature, pump frequency, cooling towers in use, air temperature and humidity, CO₂, pressure difference, energy, run time | Chiller losing efficiency, pump fault, stuck valve, blocked filter, wrong season mode | BACnet/IP, Modbus RTU | Change settings, start or stop at the best time, filter work order | Temperature and humidity in range 98% of the time; less energy per passenger |
| Lighting in buildings (ICMS) | Circuit state, dimming, brightness, switching count, energy | Circuit fault, failed lamp, schedule not applied | BACnet, DALI, KNX | Dim by area, change scene, work order | 99% of circuits controllable |
| Power, UPS, generators (EPMS) | Voltage, current, power factor, harmonics, switch state, UPS load and reserve time, generator state | Voltage dip, overload, ageing UPS battery, failed switchover | Modbus, OPC UA, IEC 61850 (optional) | **Advice only** | 99.99% available |
| Escalators, lifts, walkways (EEMS) | State, speed difference, handrail, vibration, emergency stop, run hours | Emergency stop, handrail out of step, chain wear | BACnet, Modbus | **Advice only**: people close it, guide passengers, work order | Response within 5 min at peak |
| Boarding bridges (BBMS) | Lift, travel and rotation state, load, levelling, interlocks, emergency descent, wind speed | Interlock or levelling fault, worn hydraulics or drive, too much wind | Controller, OPC UA | **Advice only** | 99.9% of planned bridge use possible |
| Airfield lighting (AGL) | State of each lamp, circuit current and insulation, regulator brightness step, share of working lamps | Failed lamp, falling insulation, regulator fault, lost monitoring | Lighting control system | **Advice only**; inspection fits between flights | Per maintenance standards (batch 6) |
| Cameras, access, perimeter | Cameras online, door state, patrols, perimeter alarms | No picture, device offline, false alarm | Interfaces of the security system | Switch to spare channel, send staff | 99% of devices online |
| Flight and passenger data (AODB) | Flight waves, use of gates and baggage belts, people per area (estimated) | Large delays, resource conflict, crowding | Airport message service, web interface | Open counters, reassign resources, inform passengers | Mean waiting time, on-time release |
