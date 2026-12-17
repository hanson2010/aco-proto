# Open-source survey for ACO

Checked 2026-12-12 against GitHub. Stars, last push and licence come from the GitHub API.
Capabilities come from each project's README, documentation or source files. Except uPlot and Tabler
Icons, **nothing was installed or run**, so every capability below is the project's own claim.

## Conclusion

No project found covers the ACO loop for an airport. The parts exist separately:

| ACO needs | Closest project | Verdict |
|---|---|---|
| Alert deduplication, grouping, incidents | Keep | Reference: ACO groups alerts itself, because it needs its own graph for this |
| Industrial protocol reads, downtime diagnosis, action audit | Industrial-AIOps | Reference: ideas for cause ranking and learning |
| Simulated equipment with fault injection | ProtoForge | Reference: ideas for sensor faults |
| Failure modes and work-order sample data | AssetOpsBench | Reuse data, not the runtime |
| Airport flights, passengers, bags | arthur-airport | Reference; possible later data source |
| Charts and symbols of the web interface | uPlot, Tabler Icons | Used, copied into the repository (both MIT) |
| LLM-assisted investigation | HolmesGPT | Not used: it reads live IT systems, not ACO's records. Idea taken: a loop of read-only queries |

None of these is run or linked to ACO. What ACO learned from Keep, ProtoForge and Industrial-AIOps is in
[open-source-lessons.md](open-source-lessons.md).

What ACO has to build, because nothing surveyed provides it:

1. One resource graph spanning IT and airport equipment, with typed relations that state
   which way a failure spreads.
2. Root-cause ranking over that graph, with the triggering change kept separate.
3. Risk tiers in which safety-critical airport systems can never be acted on automatically.
4. Review results that become inspection items, change rules and failure modes.

## Leading candidates

### Keep: alerts and incidents
[keephq/keep](https://github.com/keephq/keep) · 12,605 stars · pushed 2026-12-05 · MIT, except `ee/` · Python

- **Fits:** deduplicates, correlates and enriches alerts, and has incidents, maintenance
  windows and workflows. Its Compose file stores data in SQLite.
- **Gaps:** topology is made of services and dependencies, with no equipment, power or
  location relations. Topology correlation groups alerts when several services of one
  application are affected; its documentation describes no root-cause ranking.
- **Cost:** backend, frontend and websocket containers, and a long list of Python dependencies.

### Industrial-AIOps: electromechanical side
[industrial-aiops/industrial-aiops](https://github.com/industrial-aiops/industrial-aiops) · 16 stars · created 2026-06-28 · MIT · Python

- **Fits:** reads Modbus, BACnet, OPC UA, MQTT and others. Analysis is deterministic and
  cites evidence, and needs no LLM. It has SQLite audit and history stores, risk tiers,
  approval and undo, and a warehouse edition aimed at conveyors and sorters.
- **Gaps:** no IT domain. Its README reports no protocol verified on physical equipment.
- **Risk:** very young, and one contributor wrote all 601 listed commits.

### ProtoForge: equipment simulator
[suoten/ProtoForge](https://github.com/suoten/ProtoForge) · 351 stars · created 2026-04-24 · MIT · Python

- **Fits:** simulates Modbus, BACnet, OPC UA, MQTT and more, with 9 fault types including
  drift, stuck sensors and packet loss. Uses SQLite by default and supports Windows.
- **Gaps:** it simulates devices and protocols. It has no IT services, flights or incidents.

### AssetOpsBench: failure knowledge
[IBM/AssetOpsBench](https://github.com/IBM/AssetOpsBench) · 2,583 stars · pushed 2026-12-10 · Apache-2.0 · Python

- **Fits:** 141 expert-written scenarios, failure modes by asset class, work-order samples
  and vibration tools. Useful for the HVAC and predictive-maintenance scenarios.
- **Gaps:** it is a benchmark for AI agents, not an operations system. Its servers need CouchDB. It has nothing on
  conveyors, and its repository holds only two small samples of failure modes (checked 2026-12-13).

### arthur-airport: closest airport project
[Jupiter41/arthur-airport](https://github.com/Jupiter41/arthur-airport) · 13 stars · pushed 2026-11-27 · MIT, with a notice that it is for educational and portfolio use · several languages

- **Fits:** simulates flights, passengers, baggage and incidents. Its decision history links
  detection, ranked reasoning, approval, execution and measured outcome, which is close to
  the ACO action record.
- **Gaps:** the data model covers operations, not equipment: no conveyors, power circuits,
  hosts or maintenance.
- **Cost:** Kafka, Neo4j and several services, the opposite of a SQLite prototype.

## Ongrid in detail

[Ongrid](https://github.com/ongridio/ongrid), v0.22.5, 1,322 stars, created 2026-05-23, two main
authors. Source, design documents and roadmap read on 2026-12-12; not run. The roadmap is dated
2026-06-06, so items marked "planned" may have changed where the code was not checked.

- **Fit:** an LLM agent for servers, Kubernetes, network devices and databases. It has real data
  collection, dashboards, alerts against normal values, forecasts and burn rates, human approval
  with audit, chat channels including DingTalk and WeCom, knowledge search and eight synthetic
  diagnosis cases.
- **Gaps:** no Modbus, BACnet or OPC UA, no flight data and no safety-critical tier. Suppression
  covers two fixed cases; grouping of linked alerts, similar past incidents and an availability
  board are planned. No check of recovery after an action was found.
- **Impact search:** each relation type defines its failure direction, but `expand_topology` does not
  use it. For "depends on", a search limited to "downstream" appears to return what a resource needs,
  not what it affects. The default searches both ways.
- **Cost:** a Linux server with about a dozen containers. MySQL is the default database; SQLite can be
  set. Prometheus, Loki, Tempo and Qdrant hold the other data.
- **Licence:** AGPL-3.0. Including its code would probably place ACO under the same licence.
- **Verdict:** reference. No code is copied. ACO adopts these ideas:

| Idea | Where in ACO |
|---|---|
| A failed query, an empty result and a normal value are different | `incident-correlation`, `assisted-analysis` |
| The same observation counts once | `incident-correlation` |
| "No change recorded" does not prove that nothing changed | `incident-correlation` |
| "Cause unknown" is a valid result | `incident-correlation`, `assisted-analysis` |
| Test cases list conclusions that are not allowed | `scenario-replay`, `assisted-analysis` |
| Repeated alerts are combined; one alert for a failed connection | `alert-priority` |
| Roles admin, user and viewer | `roles-and-access` |

## Projects named in the overview document

| Project | Licence | Finding for ACO |
|---|---|---|
| [Ongrid](https://github.com/ongridio/ongrid) | AGPL-3.0 | Closest match on the IT side. Reference; see [Ongrid in detail](#ongrid-in-detail) |
| [DataBuff](https://github.com/databufflabs/databuff) | AGPL-3.0 | Application monitoring with AI diagnosis. IT only |
| [AegisOps (御枢)](https://github.com/knot07/AegisOps) | Apache-2.0 | Security operations, not system or equipment operations |
| [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) | Apache-2.0 | Read-only LLM investigator, CNCF Sandbox. Not used: it reads live IT systems, not ACO's records |
| [HertzBeat](https://github.com/apache/hertzbeat) | Apache-2.0 | Agentless monitoring. Useful only with real IT targets |
| [IoT DC3](https://github.com/pnoker/iot-dc3) | AGPL-3.0 or commercial | 36 protocol drivers, but needs PostgreSQL and RabbitMQ. Too heavy for now |
| [Nightingale (Flashcat)](https://github.com/ccfos/nightingale) | Apache-2.0 | Mature alerting. Its default install starts MySQL, Redis and VictoriaMetrics |
| [Rundeck](https://github.com/rundeck/rundeck) | Apache-2.0 | Runbook automation. Not needed while every action is simulated |
| [Ansible](https://github.com/ansible/ansible) | GPL-3.0 | Same as Rundeck |
| [SigNoz](https://github.com/SigNoz/signoz) | MIT, except enterprise folders | Full observability stack. Not needed for simulated telemetry |
| [RAGFlow](https://github.com/infiniflow/ragflow) | Apache-2.0 | Not used: needs Docker, 16 GB of memory and several servers |
| [Dify](https://github.com/langgenius/dify) | Custom; not reviewed | Not used: a platform of its own for a small search |
| [LangGraph](https://github.com/langchain-ai/langgraph) | MIT | Revisit when agents are in scope |
| [PyOD](https://github.com/yzhao062/pyod) | BSD-2-Clause | Anomaly detection library. Candidate for the baggage scenario |
| [Open Policy Agent](https://github.com/open-policy-agent/opa) | Apache-2.0 | More than a few fixed risk rules need |
| [Flowise](https://github.com/FlowiseAI/Flowise) | Custom; not reviewed | **Repository archived. Do not adopt** |
| [Redpanda](https://github.com/redpanda-data/redpanda) | Redpanda Community Edition License | **Repository archived**; releases continue under a new licence. Not needed with SQLite |
| [Weftrix](https://github.com/suwtyunwei/Weftrix) | Apache-2.0 | General agent platform (matched by name). Not specific to operations |
| STAROps | None found | Only [skills and best-practice repositories](https://github.com/aliyun-sls/sls-doc-skills) found, no product source |
| gzz-ai-devops | None found | No GitHub repository found under this name |

## Also examined

| Project | Licence | Finding for ACO |
|---|---|---|
| [emma-sue/AegisOps](https://github.com/emma-sue/AegisOps) | None stated | Covers inspection, diagnosis, approval and result checks for IT. Without a licence its code cannot be reused |
| [ushalabs/AegisOps](https://github.com/ushalabs/AegisOps) | None stated | Covers detection to postmortem for IT. Same licence problem |
| [Kubernaut](https://github.com/jordigilh/kubernaut) | Apache-2.0 | Approval, execution and effectiveness checks, for Kubernetes only. Good design reference |
| [Aurora](https://github.com/Arvo-AI/aurora) | Apache-2.0 | LLM investigation for cloud systems. Needs PostgreSQL, Redis and Memgraph |
| [RustOps](https://github.com/marcuspat/rustops) | Apache-2.0 | Similar analysis features, but early-stage, in memory, with simulated remediation |
| [BlueKing CMDB](https://github.com/TencentBlueKing/bk-cmdb) | MIT | Large enterprise CMDB |
| [veops CMDB](https://github.com/veops/cmdb) | AGPL-3.0 | Flexible CMDB. Needs MySQL and Redis |
| [NetBox](https://github.com/netbox-community/netbox) | Apache-2.0 | Network and data-center inventory |
| [FUXA](https://github.com/frangoteam/FUXA) | MIT | Equipment dashboards with SQLite history. Not used: the web interface shows IT and equipment together |
| [ThingsBoard](https://github.com/thingsboard/thingsboard) | BUSL 1.1 from version 4.4 | Source-available, not open source |
| [Brick](https://github.com/BrickSchema/Brick) | BSD-3-Clause | Building equipment vocabulary. Source of type names for HVAC |
| [Airport ontology (Willow copy)](https://github.com/evmoreno/opendigitaltwins-airport) | MIT | Airport equipment vocabulary. Unmaintained copy from 2022; the original was not found |

## Limits of this survey

- Searches used English and some Chinese keywords on GitHub. Gitee was not searched.
- For the projects in the last two tables, only metadata and README text were checked.
- AGPL projects can be run unmodified as separate programs. Copying their code into ACO,
  or modifying them, brings AGPL obligations.
