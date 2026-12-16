# Design

Status: agreed by the user and built on 2026-12-13.

## Context

Every feature of ACO can be used from the command line. The services behind the commands already check rights, hold names
in both languages and return structured data.

A prototype was made on 2026-12-13 with the data of a real run of `flight-peak-change`, waiting for an approval. It has the
overview and the incident page, in light and dark and in both languages. Its buttons change nothing. It showed:

- Reading the state of all 349 resources takes 9 ms, an incident 10 ms and its flights 20 ms.
- Only 39 of the 349 resources send data in this run. Most of the overview is therefore "no data", and has to look calm.
- A run saves its records after every step. A page can follow it without a change in the simulation.

## Goals / Non-Goals

**Goals:**
- One modern web interface for both domains, from the overview to the lesson.
- The state can be read at a glance, also by people who cannot tell red from green.
- Approvals, notes and exports with the same rights as on the command line.

**Non-Goals:**
- Access from other computers, passwords.
- 3D model, map of the airport, app for phones. Pages can be read on a narrow screen.
- Building own dashboards.

## Decisions

### What existing software shows

| Software | Taken as an idea | Not taken |
|---|---|---|
| [PagerDuty Operations Console](https://docs.pagerduty.com/ai-automation/aiops/operations-console) | Incidents by priority, side panel with details, filter by state | Configurable columns |
| [Keep](https://docs.keephq.dev/incidents/overview) | Incident page with summary, services, timeline and relations | Chat with an LLM as the center |
| [Datadog service map](https://docs.datadoghq.com/tracing/services/services_map/) | Diagram in columns, state as border colour, details on click | Customer side on the left: ACO starts with the cause, as the failure spreads |
| [Frequentis AirportSUITE](https://www.frequentis.com/en/node/4604), [Amadeus Virtual APOC](https://amadeus.com/en/airports/products/virtual-airport-operations-center-apoc) | One view for all teams of the airport, adapted to the role | Map |
| [High-performance control room displays](https://control.com/technical-articles/going-gray/) | Neutral colours for normal, strong colours only for what is abnormal, always with a shape or text | – |

### Reuse

| Part | Version | Licence | Use |
|---|---|---|---|
| [uPlot](https://github.com/leeoniya/uPlot) | 1.6.32 | MIT | Charts. 50 KB, no further dependencies |
| [Tabler Icons](https://github.com/tabler/tabler-icons) | 3.58.0 | MIT | About 30 symbols, as single files |

Both are copied into the repository with their licences. ACO needs no internet and no installation for them.

Looked at and not used:

| Part | Reason |
|---|---|
| Grafana | AGPL-3.0, a second server, and it cannot show approvals or the path to the lesson |
| Tabler, Carbon (complete page designs) | Large, and made for general administration pages |
| ECharts | 1.1 MB. uPlot covers the charts that ACO needs |
| Cytoscape.js, ELK | Made for large networks that people move around. The failure path has few, ordered columns |
| React, Vue and similar | Need Node.js and a build step |

The server is the web server of Python's standard library. Pages are plain HTML, CSS and JavaScript.

### Pages

| Page | Content |
|---|---|
| Overview | State in one sentence, decision that waits, open incidents, load against limits, state of all resources, flights |
| Incidents | Open and closed incidents, and one page for each: steps, failure path, evidence, timeline, decision, services, notes, work orders, similar incidents, LLM answers |
| Services | Availability against the 99.95% target, minutes left, affected flights |
| Equipment | Condition and wear, cooling, power, crowding, inspections, maintenance |
| Reviews | Reviews, lessons, preventive records, figures, comparison of runs |
| Simulation | Start, follow and continue a run, mode |
| Settings | Own language, view and choice of messages; people and roles for admins |

Loading and checking catalogue files, learning and measuring an LLM stay on the command line.

**Overview by view:** The IT view starts with all resources. The airport view starts with services and flights. Both show
the waiting decision at the top.

### Look

| Subject | Decision |
|---|---|
| Colours | Neutral grey and white, petrol for everything that can be clicked, red and amber only for states |
| States | Abnormal: red with a dot. Depends on the cause: amber frame. Normal: grey. No data: dashed and empty. Each has its name next to it |
| Light and dark | Both. The first visit follows the computer |
| Fonts | Those of the computer. Nothing is loaded |
| Size | Made for 1280 pixels and wider |
| Side panel | A border on both sides. The right one separates it from the scroll bar of the browser |

### Incident page
- **Steps:** Detected, cause, proposal, approval, action, check, review, lesson. A step without a record stays visible as "Not
  done yet".
- **Failure path:** From the cause on the left to the airport services on the right. Equal resources, such as 12 displays, are one
  box. A resource that only depends on the cause is marked differently from one with abnormal readings.
- **Charts:** Reading, usual range, limit, and the time of a change.
- **Original records:** Logs, documents and texts by people stay in their language and are marked as original. A translation
  is shown next to them, marked as such. ACO makes no translations itself.

### Live state
The page asks every 2 seconds whether something has changed, and then loads only that. A run can go on at full speed, at 30 times
the real speed (default), at 120 times or in real time. Only one run at a time can be active.

### Access

| Subject | Decision |
|---|---|
| Start | `python -m aco serve`, then `http://127.0.0.1:8080`. `--port` changes the port |
| Reachable from | Only this computer |
| Person | Chosen from a list, without a password, as on the command line |
| Rights | Checked by the services on every request. A button that the role may not use is not shown |
| Other websites | Cannot send commands to ACO: requests that change something need the right origin and a key of the page |
| Texts from outside | Always shown as text, never run as code |

Before ACO is offered on a network, it needs passwords or the sign-in of the airport. That would be a change of its own.

### Export
Reviews, figures and comparisons can be saved as one HTML file with everything inside. It can be opened in every browser and printed
or saved as PDF. It names the sources, the time of export and the simulated data, and marks what is not confirmed. It contains only what
the person's role may see. The Markdown export of the commands stays.

### Language
The server writes names and texts in the language of the request. After a change of language the page asks again, and keeps the open
incident and what was typed.

### Place in the program
A new area `web` comes after `assistant` and uses the services of all others.

| File | Content |
|---|---|
| `commands.py` | `serve` |
| `server.py` | Requests, origin, files |
| `service.py` | Requests of the pages, which commands they may run |
| `views.py` | Data of each page |
| `timeline.py`, `diagram.py` | Steps and timeline of an incident, failure path |
| `runs.py` | The active run in the background |
| `export.py` | HTML documents |
| `pages/` | HTML, CSS, JavaScript, uPlot, symbols |

No new tables. The services of the other areas change only where they do not yet offer something as data.

## Risks

| Risk | Measure |
|---|---|
| The pages repeat rules of ACO | Pages only show. Rules stay in the services |
| Long texts and Chinese break the layout | Checked with pictures of every page in both languages |
| Sign-in without a password is taken for secure | Start message and README state it |

## Checks

| Check | Extent |
|---|---|
| While building | Tests of the changed areas |
| Server | Every request with every role, wrong origin, unknown address, text with HTML in it |
| Pages | Pictures in Chrome: both languages, light and dark, 1440 and 500 pixels |
| Size | Overview with 349 resources and 1,500 measuring points in less than 1 second |
| Voltage dip, waiting approval, change of language with a typed note | Once from start to end in the browser |
| Full test suite | Once, at the end |

Results of 2026-12-13:

| Check | Result |
|---|---|
| Server | Roles, wrong origin, missing key, unknown address and text with HTML are tested in `tests/test_web.py` |
| Pages | Every page looked at in Chrome. Not every combination of page, language, colours and width has a picture |
| Size | Overview with 349 resources and 1,607 measuring points in 0.16 to 0.22 s. The equipment page after 5 days of readings takes 2 s the first time |
| Voltage dip | The failure path leads from the power supply to baggage, cooling and the server room |
| Waiting approval, change of language with a typed note | Approved, continued and closed in the browser; the note and the open incident were kept |
| LLM | Checked with a stand-in; no real model was connected |
| Full test suite | 563 tests, 0 with problems, 395 s |
