# Protocols

ACO reads the simulated airport over these protocols:

| Protocol | Used for | Read in the sample airport | Version and login |
|---|---|---|---|
| Modbus TCP | Industrial equipment, older | First baggage hall controller, power, airfield lighting, boarding bridges, fence controllers | No login |
| OPC UA | Industrial equipment, newer | Second baggage hall controller | Binary over TCP; name and password, without encryption |
| BACnet/IP | Building equipment | Chillers, air handlers, escalators, fire alarms, terminal lighting, staff doors | No login |
| SNMP | Network and power devices | Core and distribution switches, access switches of the east pier, UPS and climate sensors of the server rooms, video recorders with their cameras | 2c, community |
| IPMI | Server hardware, older | Hardware of server `b-03` | 1.5 with MD5; not 2.0 |
| Redfish | Server hardware, successor of IPMI | Hardware of server `a-03` | HTTPS, name and password |
| Prometheus | Software; ACO fetches the metrics | Servers `a-01`, `a-03`, `b-01`, `b-03`, flight information gateway | Text format of Prometheus and OpenMetrics |
| OTLP (OpenTelemetry) | Software; it sends its metrics by itself | Ten applications | Metrics over HTTP as JSON; not gRPC or Protobuf |
| JDBC/PostgreSQL | Databases | Databases `airport`, `fids-01` | Protocol 3 of PostgreSQL, without Java; password as text or MD5, not SCRAM |
| REST | General purpose | Airport message service | JSON over HTTPS, token |
| MQTT | General purpose; devices publish messages to a broker | Displays of the east pier and the operations center | 3.1.1, name and password |

The help topic Data sources on the web pages explains each protocol. Data sources at the top of the overview (technical view) opens,
for each measuring-point file, the last question of ACO in the run, the answer and the readings made of them; the side panel of a resource shows those of its own. Logins are
replaced by as many stars.

## Measuring points

One file in `catalogue/points/` describes one network address. `address` can only be on this computer, and for OTLP it is where ACO receives.

| Field of the file | Meaning |
|---|---|
| `controller` | The resource that answers |
| `protocol` | A protocol of the table below |
| `access` | OPC UA: `user:password`, or nothing for a login without a name. SNMP: community, `public` if it is missing. HTTP: `user:password` or a token. Others: `user:password` |
| `certificate` | Redfish, Prometheus, REST: file in `catalogue/certificates/`; ACO then uses HTTPS |
| `path` | Prometheus: `/metrics` if it is missing. OPC UA: path of the endpoint, `/` if it is missing |
| `database` | JDBC/PostgreSQL: the user name if it is missing |

Logins are stored as plain text and belong only to the simulation.

| Protocol | `address` of a point | Example |
|---|---|---|
| Modbus TCP | Table and number; `form` states the data type | `input:2` |
| OPC UA | Node id with a number or a name of at most 120 characters | `ns=2;s=cv-t3-005.vibration` |
| BACnet/IP | Object | `analog-input:1` |
| SNMP | Object identifier | `1.3.6.1.2.1.2.2.1.14.1` |
| IPMI | Sensor number; the raw value is one byte | `sensor:48` |
| Redfish, REST | Path, `#`, place in the JSON document | `/api/overview#/messages/delivered` |
| Prometheus | Name and as many labels as make it unique | `http_requests_total{state="completed"}` |
| OTLP | `service.name`, `/`, name of the metric | `fids-core/http.server.requests` |
| JDBC/PostgreSQL | View and column; the view has one row | `aco_load.connections_used` |
| MQTT | Topic, `#`, place in the JSON message; the broker must retain the message | `airport/displays/east-01/state#/data_age_s` |

`"counter": true` marks a value that only grows. ACO stores its growth per second multiplied by `scale`, so 60 gives a value
per minute.

A reading is bad if it is outside `valid`, or if an OPC UA server marks it as bad. ACO stores bad readings but does not use
them.

## Scenarios

The scenarios below show the protocols of IT components. Scenarios with `"through_points": true` read everything through
measuring points; in the others, the simulation hands the data to ACO directly.

```
python -m aco run protocols-quiet
```

| Scenario | What happens |
|---|---|
| `protocols-quiet` | All protocols, nothing goes wrong |
| `protocols-database` | A wrong database setting slows the flight information services |
| `protocols-pier` | A switch fails, and the displays behind it send nothing |
| `protocols-server-fan` | The fan of a server fails and its processor gets hot |
| `protocols-sensor` | The vibration sensor of a conveyor breaks and gives 40 mm/s, which its controller marks as bad. ACO reports missing data, not a fault of the conveyor |
| `protocols-outage` | ACO loses the connection to its data sources for 8 minutes and adds the readings later |
| `protocols-login` | The message service refuses the login. ACO states that the cause is unknown, because the service goes on writing logs |
| `protocols-faulty` | Counters begin again at 0, and answers are cut off, missing or refused for half a minute: no incident |

## Faults of interfaces and sensors

A scenario with `"through_points": true` can state in `interfaces` what goes wrong between ACO and a `controller`, from
`at_minute` for `minutes`, or until the end. `protocol` is needed only if one `controller` has several files.

| `how` | Meaning |
|---|---|
| `silent` | No answer |
| `cut` | Answers end in the middle |
| `denied` | The login is refused |
| `restarted` | Counters begin again at 0 at `at_minute` |

`sensors` states broken sensors: `resource`, `metric`, `at_minute`, `minutes` as above, the `value` that the sensor gives, and
the `quality` that its controller states: `good`, `uncertain` or `bad`. Only OPC UA passes the quality on; over every other
protocol the value arrives as good. Counters keep their value.

## Real-time readings

Read the simulated IT components and MEC equipment over the network in real time. Run each command in its own window and stop it with
Ctrl+C. These readings are stored, not analysed. `protocols-quiet` instead of `conveyor-wear` starts all protocols:

```
python -m aco equipment conveyor-wear
python -m aco collect --by Li
```

ACO only reads: it refuses and records every other request. `points` shows these refusals. Measuring
points can only use addresses of this computer. If ACO cannot be reached, `collect` keeps the readings of the last 72
hours and delivers them later.
