# ACO – Airport Cognitive Operations

A prototype that describes the IT components and the MEC (electromechanical) equipment of an airport, shows how a failure spreads
between them, finds the likely cause of simulated faults, undoes them after approval, finds conveyors and
escalators that wear, warns before a power circuit reaches its limit, and proposes settings that save cooling energy. It comes with a fictional airport. All data, equipment and actions are simulated.

| Term | Meaning |
|---|---|
| Resource | Everything that ACO describes: IT components, MEC equipment, places and airport services. A CMDB calls it a configuration item (CI) |
| IT component | Hardware and software, such as servers, switches, displays, databases and applications |
| MEC equipment | Electromechanical equipment, such as conveyors, escalators, chillers, UPS and airfield lighting, with its controllers |

## Install

Python 3.14 with SQLite 3.37 or newer is needed, no other packages. Check with
`python -c "import sqlite3; print(sqlite3.sqlite_version)"`. If the SQLite of your system is older, install Python
with [uv](https://docs.astral.sh/uv/), which brings its own: `uv venv --python 3.14`. Run every command in this folder.

## Start

Enter the first admin and tell ACO who you are. Then add the others, here one for each role:

```
python -m aco person Li --role admin
python -m aco me Li
python -m aco person Chen --role duty-manager
python -m aco person Wang --role supervisor
python -m aco person Zhao --role engineer
python -m aco person Gao --role viewer
```

| Role | May do |
|---|---|
| `admin` | Everything: all that the others may, and manage people, data and settings such as the mode. No work is sent to an admin |
| `duty-manager` | See everything. Act in place of the supervisor on what was escalated |
| `supervisor` | Do all that an engineer may, run scenarios, work on incidents, send engineers, approve and reject actions, and decide about drafts, reference cases and follow-up work |
| `engineer` | See everything, enter what a check found, close work orders, record inspections and report problems |
| `viewer` | See everything and change nothing but the own settings, for corporate management or the video wall |

An incident has one open work order for each resource, which ACO updates. A new or changed one goes to the engineers. When it is overdue, the supervisors are told, and after the same time again the duty
managers. An incident that nobody takes charge of goes the same way. An action at a high risk needs two different people.

People without a role can use only `--help`, `lang` and `me`. `--by NAME` carries out one command as another
person. ACO does not check passwords: everybody who can start it can use every name.

Load all data of the sample airport before the first simulation. Only an admin can load data, and only with
commands:

```
python -m aco load catalogue/airport --source airport
python -m aco load-points
python -m aco load-failures
```

| Command | Loads |
|---|---|
| `load` | The resources of the airport and how they depend on each other |
| `load-points` | The measuring points through which ACO reads IT components and MEC equipment; many scenarios do not start without them |
| `load-failures` | How MEC equipment fails; incidents then name the failures that fit the readings |

The commands in the documents are those of the supervisor, except where `--by` names somebody else. Switch to the supervisor,
and list the people as the viewer:

```
python -m aco me Wang
python -m aco people --by Gao
```

## Web interface

```
python -m aco serve
```

Open http://127.0.0.1:8080 in a browser on this computer; other computers cannot open it (see [On a server](#on-a-server)). `--port N` uses another port. `--watch`
starts ACO again when its Python code, texts or page files change, for development. Ctrl+C stops ACO and ends an active run;
so does a new start. Choose your name at the top right: there are no passwords here either.

`./aco.sh start` on Linux and `.\aco.ps1 start` on Windows run it in the background instead, and `stop`, `restart`, `status` and
`log` do what they say. If Windows does not allow scripts, use `powershell -ExecutionPolicy Bypass -File aco.ps1 start`. They read
`~/.config/aco/aco.env` or `%APPDATA%\aco\aco.env`, which the first start creates: `ACO_VENV` sets the Python environment (`.venv` in this folder
if not set), and the `ACO_LLM_` variables connect an LLM ([LLM support](docs/llm.md)).

| Page | Content |
|---|---|
| Overview | For managers, what needs attention now: open incidents, and power circuits near their limit. The business view shows airport services with their availability this month, a plan of what passengers and bags use, colored by services, and Gates and passengers: the flights at each gate and, below them, the passengers departing and arriving each quarter hour. The technical view shows IT components and MEC equipment by type or by owning system, a plan colored by equipment, load against limits with the measures, cooling, and whether all data sources answer; Data sources opens them by protocol, with the last question and answer of each controller in the run, or shows which resource speaks for which others and which have no data source. A resource opens in a side panel, with its own data source |
| Supervisor | For the supervisor of a shift: causes to confirm or to have checked by an engineer on site, actions to approve, follow-up work to approve, proposed by reviews or the LLM, the open incidents, the open work of the engineers, maintenance windows, and the areas where a fire alarm stops ACO's actions (the alarm itself opens an incident). An incident opens on its own page: how the failure spreads, evidence, timeline, actions to approve, work orders and notes |
| Engineer | For the engineers on site: work orders, first the checks of a cause with their result to enter; inspections, follow-up work, and the condition of equipment that wears |
| Simulation | Read what each scenario is about, what happens in it and what ACO should find. Start, continue or end a run, change its speed, and choose what ACO may do in every run: act, or only advise (propose and rehearse actions, carried out by people as work orders). When ACO may act, a run stops until you continue it when an action needs approval and, unless you switch this off at the start, when a cause needs confirming. Run the same scenario in both modes to see the time that ACO saved |
| Reviews | What ACO brought in the run shown: the time and the cooling energy it saved, against the same run without its actions, which ACO calculates itself, and how early it warned of safety limits. All closed incidents, the latest first, each with its review and the reports of the LLM on its own page, where it can be kept as a reference case for later incidents; statistics over all runs with their goals, also apart for the runs in which ACO acted and in which it only advised, and the runbooks with their steps, where a runbook drafted by the LLM is accepted or declined |
| Ask ACO | On every page: the agent in the side panel, where an [LLM](docs/llm.md) answers questions about the run, an incident, a resource or the documents, explains, suggests, drafts runbooks, proposes follow-up work and writes reports. In Act mode ACO also asks the LLM by itself about incidents whose cause the scoring leaves open. What comes from the LLM has the mark LLM; it only suggests |
| Settings | Your view and messages; people and roles for admins |
| Help | Getting started, the model of the airport as an ontology (types, resources, fields, relations, rules, actions and decisions, with an example and diagrams from the loaded airport), the data sources and their protocols, how operations work and causes are scored, and a glossary. The ⓘ marks on the other pages explain each part, and lead here when clicked |

Everybody with a role can open every page; the role decides what a person may do there, and whether the overview, Supervisor or Engineer opens first. Before the first run, only Simulation, Reviews,
Settings and Help are shown.

http://127.0.0.1:8080/#/wall is a view for the video wall of an operations center, without menu, that fills the browser window:
how much equipment is failing, at risk or stopped sending data, open incidents with what they put at risk, decisions waiting, work on site and the next 24 hours, the plan with a mark for each incident and the passengers of the next three hours, every service
with its downtime this month, the flights and passengers of the next hour and those that incidents affect, whether ACO may act,
a warning when ACO has not answered for 10 s (amber) or 30 s (red), and the last 10 changes as a moving line. Show it
full screen (F11, or Chrome with `--kiosk`) on this computer; it loads itself again when ACO is started again.
It shows the language chosen in the browser; #/wall/en and #/wall/zh-CN always show English or Chinese.
It shows the run chosen on the other pages of the same browser, and says when that is an older run.

Choose the speed "As fast as possible" for scenarios that simulate a week. One run at a time can be active on the pages. Export
saves a review, the statistics, a comparison or a draft as one HTML file, which a browser can print or save as PDF.

Loading and confirming data, `learn` and `measure` are possible only with commands, except that an admin can load the sample
airport on the Simulation page while no airport is loaded.

## On a server

```
python -m aco password Li --by Li
python -m aco serve --public https://aco.example.com
```

With `--public URL`, people open that address and sign in with their name and password; the person of every request is the
one signed in. `aco password NAME` sets a password (at least 10 characters; it asks twice). `--one-time` instead shows a random
one that has to be changed at the first sign-in; on the Settings page people change their own password and admins reset
another's to such a one. A sign-in ends on sign-out, after 12 hours without use, or when the password or role changes. After 5
wrong passwords within 15 minutes for a name or an address, sign-ins from them wait 15 minutes. The video wall needs a sign-in
too, best with a viewer.

ACO listens on 127.0.0.1:8080 (`--host`, `--port`); a front server on the same computer provides HTTPS and passes requests on,
for example Caddy with this Caddyfile:

```
aco.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

Start ACO as a service that is started again after a restart (systemd on Linux, a task at startup on Windows). Stopping
or starting it again ends the active run. On Debian with your clone in /opt/aco and [uv](https://docs.astral.sh/uv/)
installed for you, the files in [deploy](deploy/) run it as the existing user `www`, with its environment variables in
/etc/aco/aco.env, the database and settings in /var/lib/aco and the log in /var/log/aco/aco.log. Set your address in
`deploy/aco.service` first:

```
cd /opt/aco
sudo install -d -m 750 -o www -g www /var/lib/aco /var/log/aco
sudo install -d /etc/aco && sudo install -m 640 -g www deploy/aco.env.example /etc/aco/aco.env
sudo env UV_PYTHON_INSTALL_DIR=/opt/python "$(command -v uv)" python install 3.14 --no-bin
uv venv --python /opt/python/cpython-3.14-linux-x86_64-gnu/bin/python3.14
sudo install deploy/aco /usr/local/bin/aco
sudo cp deploy/aco.service /etc/systemd/system/ && sudo cp deploy/aco.logrotate /etc/logrotate.d/aco
aco person Li --role admin && aco password Li --by Li
sudo systemctl enable --now aco
```

`aco COMMAND` runs a command as the service does. In /etc/aco/aco.env, `ACO_DB` and `ACO_HOME` set the database file and
the settings folder, and the `ACO_LLM_` variables connect an LLM ([LLM support](docs/llm.md)); restart the service after a
change. Unexpected errors go to the log with their traceback. Commands on the server need no password:
whoever can use them there can act as any name with `--by`.

## Documentation

| Document | Content |
|---|---|
| [Guide](docs/guide.md) | Commands by task: incidents, actions, equipment, cooling, power and statistics |
| [Protocols](docs/protocols.md) | Protocols, measuring points, simulated faults and real-time readings |
| [Reference](docs/reference.md) | Scores, tiers and risks, options and language |
| [LLM support](docs/llm.md) | Documents, `ask` and the connection to an LLM |
| [Your own data](docs/data.md) | The files in `catalogue/` |
| [Architecture](docs/architecture.md) | How ACO is built |
