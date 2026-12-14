# Design

## Decisions

### Own readers and own simulated devices
Each protocol is one file in `aco/collection/`. The simulated devices in `aco/simulation/devices.py` share no code with them, so
that a mistake in one shows. On 2026-12-14 both were also checked against other software:

| Protocol | Checked against | Result |
|---|---|---|
| OPC UA | asyncua reads the simulated controller; ACO reads a server of asyncua | As expected: 7 data types, bad and uncertain values, unknown nodes, wrong password; writing refused |
| SNMP | pysnmp reads the simulated switch | As expected; SetRequest refused |
| IPMI | Login code of pyghmi | Equal. A whole session was not checked, because the IPMI 1.5 login of pyghmi fails on Python 3 |
| Redfish | Python `ssl` and `urllib` | As expected; refused without the certificate |
| Prometheus | prometheus_client, both directions | As expected |
| OTLP | Nothing else | Only the two own sides |
| JDBC/PostgreSQL | ACO reads PostgreSQL 16 | As expected; wrong password, missing view and missing column are recognised |
| REST | Python `ssl` and `urllib` | As expected; refused without the certificate |
| MQTT | paho-mqtt reads the simulated broker; ACO reads the broker amqtt | Found that messages can follow the answer to the ping; corrected |

### What each protocol covers
- **IPMI 1.5, not 2.0:** 2.0 needs AES, which the standard library lacks.
- **JDBC:** JDBC is an interface of Java. ACO speaks the network protocol of PostgreSQL, as its JDBC driver does. Each other
  database would be one more file.
- **OTLP:** metrics over HTTP as JSON. Traces, logs, gRPC and Protobuf are left out.
- **OPC UA:** login and reading of present values, over the binary protocol without encryption. Encryption needs a package. If
  a server accepts passwords only encrypted, ACO refuses to log in and does not send the password. Left out: browsing,
  subscriptions, and the times that the server states; a reading has the time at which ACO asked.

### Only reading
As before, every request passes one check. SNMP: only GetRequest. HTTP: one GET without a body; redirections are not followed.
OPC UA: login and the Read service. PostgreSQL: one SELECT of named columns from one view, in a read-only session. IPMI: login and Get Sensor Reading. MQTT: no
message is published, and none is left for later. OTLP: nothing is sent.

### Quality of a value
OPC UA states whether a value is good, uncertain or bad, and ACO stores this with the reading. Bad readings are not used, so a
broken sensor leads to a lack of data and not to a fault of the equipment. The incident names no cause.

### Counters
The collection point remembers the last look and stores the growth per second. A lower counter began again, so this look gives
no reading. A run looks at the counters once before it begins or goes on, so it gives the same readings with or without a stop.

### Several controllers at once
Over the network, up to 32 controllers are asked at the same time. One that is silent costs 2 seconds and no longer delays the
others. `collect` names those that did not answer, refused the login or sent something unusable.

### Refused login
ACO gets no readings, but the logs of the service go on. The incident names the service as best candidate with an unknown
cause. The reason, a refused login, is shown only by `collect`, not in the incident.

### Certificate and key
The key of the simulated HTTPS services is in the repository, because it protects nothing: ACO trusts its certificate only for a
file that names it, and only addresses of this computer are read. Logins in `catalogue/points/` are simulated too. Real ones would
need a safe place before real systems are connected.
