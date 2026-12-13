# Design

## Context

This is the first function of ACO. People import resources and relations from files. Later changes read
the graph to group alerts, rank causes and judge risks. There is no existing resource data, so a sample
airport with more than 300 resources is generated. More than 3,000 are possible later. Accounts and roles follow in `add-operations-priorities`.

## Goals / Non-Goals

**Goals:**
- A new kind of equipment needs only new data files.
- Every query result shows the path that explains it.
- No import silently overwrites what another source says.

**Non-Goals:**
- Automatic discovery; ACO only accepts its results with a confidence.
- Screens, accounts, and queries on past states of the graph.

## Decisions

### Python with its standard library
Python fits the later analysis and learning work, and includes SQLite, JSON and a test tool. The code
runs from the repository with `python -m aco`, so nothing has to be installed. Tests use `unittest`.

### Layout

Follows `docs/architecture.md`. A test checks its import rules.

```
aco/
  __main__.py      puts the areas together
  pkg/             languages, refusals, settings, database access, command line helpers
  graph/           commands, service, rules, store
  locales/         translation files
catalogue/
  types/           one file for each resource type
  relations.json   relation types
  settings.json    confidence limit and days until the next check
  airport/         sample resources and relations
  second-source/   one conveyor that disagrees with the sample
tools/
  make_sample.py   writes the two sample folders
tests/
```

The commands only read arguments and print. Later screens call the same functions in `graph/service.py`.

### Types are files, resources are rows
A type file gives the domain, names, required fields with their kind (text, number, yes/no, list of
values), and whether the type is always safety-critical. Types are read from the files at each start
and not stored, so there is only one place to change them. A load also checks the stored resources
against changed types and is refused if they no longer fit.

### Sample airport is generated
A script writes the sample, because 300 connected resources are hard to keep consistent by hand. Its
output is always the same, and a test fails when files and script differ. The airport is fictional, names
no real manufacturers, and contains what the 11 scenarios need. An import of CSV files was dropped, because
there is no existing data to import.

### Identifiers
An identifier has the form `domain:type:name`, for example `it:database:fids-01` or
`mec:conveyor:cv-t3-012`, in lower case. Domain and type are read from it, so a file cannot state them
differently. Identifiers never change; a renamed device keeps its identifier and gets a new display name.

### Tables

| Table | Content |
|---|---|
| `graph_resource` | Identifier, common fields, type-specific fields as JSON, source, confidence, confirmed by and at |
| `graph_relation` | Source resource, relation type, target resource, source of the entry, confidence, confirmed by and at |
| `graph_history` | Time, entry, kind of change, old and new value, source, person |
| `graph_conflict` | Entry, field, value in use, other value and its source, decision, person, time |

Each area prefixes its tables with its name; `area_version` holds the version of each area's tables.
Type-specific fields are JSON because one table per type would need a new table for each new type.
The `location` field of a resource acts as its `LOCATED_IN` relation, so it is stored only once.
A relation is identified by its two resources and its type. Times are stored in UTC.

### Loading
A load names its source and the person, for example `--source bhs-export --by li`.

1. Read and check all files; collect every error, not only the first.
2. In one transaction, compare them with the stored entries and write the differences.
3. On any error, undo everything and list all errors.

The source that first supplied an entry owns it:

| Case | Result |
|---|---|
| Owner sends a changed value | The value is changed and recorded in the history |
| Owner no longer sends the entry | The entry is removed and recorded; refused if a relation from another source still needs it |
| Another source sends the same value | Nothing changes |
| Another source sends a different value | A conflict is listed; the value in use stays |

Only resources can be in conflict. Relations from two sources both stand, and the entry of the first
source counts. A decision on a conflict is kept, so that the same two values do not raise it again. A new value does.

### Direction of failure belongs to the relation type

| Type | If this end fails | This end is affected |
|---|---|---|
| `RUNS_ON`, `DEPENDS_ON`, `LOCATED_IN` | target | source |
| `POWERS`, `CONTROLS`, `SERVES` | source | target |
| `LINKS_TO` | – | none |

Both queries use one function that turns a relation into "this affects that". The survey found a similar
project whose search ignores its own direction setting, so tests check each relation type both ways.

### Queries search in Python, not in SQL
A query reads the relations in use and searches breadth first from the given resource. Each resource is
visited once, which ends circles and gives the shortest path. A recursive SQL query was considered, but
it has to carry the path of every route, and their number can grow very fast in a graph with many
cross-links. A graph database would add a server without a benefit at this size.

Results are ordered by distance, then criticality, then identifier, so that they are always the same.
Airport services are the resources of domain APT whose type is marked as a service; they are listed
separately.

### Uncertain entries
Entries from `import` and `manual` origins have confidence 1.0 unless the file says otherwise. Entries
from `discovery` must state one. Below the limit, 0.7 by default, an entry waits for confirmation. A
path never passes through a waiting resource or relation, and the result states how many such entries
were left out. If the owner changes a confirmed entry and its confidence is still low, it waits again.

### Regular check
An entry is listed when its last confirmation, or its first load if it was never confirmed, is older than
180 days by default. Loading the same file again does not count as a confirmation.

### Commands

| Command | Purpose |
|---|---|
| `load FOLDER --source S --by NAME` | Load a catalogue |
| `show ID`, `find` with filters | Look up resources |
| `impact ID`, `causes ID` | Run the two queries |
| `pending`, `confirm ENTRY --by NAME` | Uncertain entries |
| `conflicts`, `decide NUMBER --use current\|other --by NAME` | Sources that disagree |
| `history ID`, `stale` | Past changes, entries to check |

Each command accepts `--db FILE`, `--lang` and `--json`. The exit code is 0 for success, 1 for a refused
request and 2 for wrong use of the command.

## Risks / Trade-offs

- [A wrong relation gives a confident but wrong answer] → Every result shows its path; uncertain,
  conflicting and old entries are listed.
- [Backup equipment is not considered: a rack with two supplies counts as affected by either] → The query
  answers what *can* be affected. Incidents later compare this with what really is abnormal.
- [The person's name is typed, not checked] → Acceptable until roles exist.
- [Removing a file by mistake removes its resources] → `load --check` shows all changes without
  writing them.
- [SQLite allows one writer at a time] → Acceptable for a prototype; a second load waits or is refused.
