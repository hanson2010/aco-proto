# Design

Status: agreed by the user and built on 2026-12-13, with a stand-in for the model. No real model was connected.

## Context

Rules already rank causes, propose runbooks and prepare reviews. An LLM adds explanations, second opinions, answers from
documents, and drafts. It can invent facts, so ACO checks everything it returns.

Facts checked on 2026-12-13: SQLite's built-in text search, the size of a stored incident, and the projects below.

## Goals / Non-Goals

**Goals:**
- Local models and outside services, in the two common formats.
- No statement without a checked source.
- Everything else works the same without an LLM.

**Non-Goals:**
- Running or training a model inside ACO.
- A free conversation. Each use is one task with one result.
- Several LLM agents working together.
- Reading PDF or Word files. Documents are text or Markdown files.

## Decisions

### Reuse

| Project | Result |
|---|---|
| [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) | Not used. It reads live IT systems, not ACO's records. Idea taken: a loop of read-only queries |
| [RAGFlow](https://hub.docker.com/r/infiniflow/ragflow) | Not used. It needs Docker, 16 GB of memory and several servers |
| Dify | Not used, for the same reason as RAGFlow: a platform of its own for a small search |

No package is added. ACO calls the model over HTTP with the Python standard library.

### Connection to the model
ACO knows two formats, each in one small file:

| `format` | For |
|---|---|
| `chat-completions` | OpenAI and compatible services such as Qwen, DeepSeek, GLM and Moonshot; local programs such as [Ollama](https://docs.ollama.com/capabilities/structured-outputs), llama.cpp and LM Studio |
| `claude` | Claude through its own Messages API, version 2026-10-21. Its [OpenAI-compatible address](https://platform.claude.com/docs/en/api/openai-sdk) is mainly meant for testing |

Some compatible services only promise JSON, not a given form. ACO states the form in the text as well and checks every
answer itself. A request for more records is part of the answer, so ACO does not need the function calls of a service.

| Setting in `catalogue/assistant.json` | Meaning |
|---|---|
| `format`, `address`, `model` | One of the two formats, where the model is, and its name |
| `form` | `schema` if the service can keep to a given form, otherwise `json` |
| `outside` | Whether the model runs outside the airport's own systems |
| `seconds` | Longest waiting time for one answer, 60 |
| `queries` | Most additional queries for one task, 5 |

- The key is read from the environment variable `ACO_LLM_API_KEY`. It is never stored, shown or sent in a text.
- Without an address the assistant is off. This is how the sample is delivered.
- No model runs automatically. A person starts every use, so it costs nothing unnoticed and never delays an incident.

### How a task runs

1. ACO collects the records of the task, gives each a number (`E1`, `E2`, …) and removes what the person may not see.
2. The model answers in a fixed form: statements, each with the numbers of its sources.
3. It may ask for more records: readings, events, changes, relations, runbooks, earlier incidents or documents. ACO runs these
   as read-only functions with the rights of the person. A failed or empty query is returned as such.
4. ACO checks the answer, stores it and shows it.

The stored incident of the sample has 30 KB. The task gets only the needed parts of it.

### Check of every answer

| Check | If it fails |
|---|---|
| The source number exists in this task | Statement marked "unsupported" |
| Every figure in a statement is in one of its sources | Statement marked "unsupported"; a report is refused and the difference shown |
| Named resources, runbooks and failures exist | The suggestion is dropped and the reason shown |
| The answer has the given form | One more try, then "no usable answer" |

Unsupported statements are never used in a proposal, lesson or report.

**Limit:** ACO can check that a source exists and contains the figure, not that it proves the statement. Each source is
therefore shown next to its statement.

### The five tasks

| Command | Result |
|---|---|
| `explain INCIDENT` | Suggested cause with evidence for and against, what is missing, and the check that separates two causes |
| `ask "QUESTION"` | Answer with passages, or "nothing found" |
| `suggest INCIDENT` | An existing runbook with its targets, or the draft of a new one |
| `lessons --since DATE` | Drafts of preventive records and changes to failure descriptions, from several closed incidents |
| `draft-report INCIDENT --view VIEW`, `draft-report --since DATE` | Draft of a report in the airport or the technical view |

Further commands: `answers` shows earlier uses; `drafts`, `accept-draft` and `decline-draft` handle every kind of draft in one way.

- **Cause:** The ranking and its confidence never change. If a supported suggestion differs from the first cause, the
  incident needs confirmation by a person. This also stops an action that would have run by itself.
- **Action:** It follows today's path of `request`: risk, rehearsal, approval. It always needs an admin, also with low risk.
  A runbook draft becomes a file only after an admin accepts it and it passes the checks for runbooks.
  It may not have tier T1, so that nothing written by a model ever runs without approval.
- **Lessons:** Accepted or declined like follow-ups today. A declined draft is not offered again for the same incidents.
- **Reports:** ACO fills in the figures itself. The model writes only the text around them.

### Knowledge search
`ask` first finds passages, then lets the model write the answer. Without a model it lists the passages.

| Source | Passages |
|---|---|
| Documents, loaded with `load-documents FOLDER` | One for each section |
| Failure descriptions, runbooks | One for each text, in both languages |
| Closed incidents, findings, accepted follow-ups | Summary |

- ACO compares the words of the question directly with every passage: English words without their endings, Chinese ones as pairs
  of characters. SQLite's text search (FTS5, three-character groups) found no Chinese word of two characters, such as 皮带 or
  轴承, in our trial. One method for both languages is simpler, and there are few passages.
- A passage is shown if it has at least 34% of the weight of the question, five at most. Rare words weigh more.
- For a question in the other language, the model first gives search words in both languages.
- Each document starts with title, version, owner, date, language, the roles that may read it, and whether it may be
  sent outside. A new version replaces the old one for new answers; earlier answers keep theirs.
- If passages give different values, both are shown with document and date.
- The sample gets four short invented documents, marked as such.

### What may be sent outside

| Data | Sent to an outside model |
|---|---|
| Records of simulated runs | Yes |
| Documents marked as shareable | Yes |
| Other documents | No; the person is told why |
| Names of people | No; replaced by their role |
| Keys, settings, reports of refused access | Never |

`assistant` shows the settings and which kinds of data were sent, and `assistant --off` switches it off.

### Text from outside is data
Logs, reports and documents can contain instructions. They are sent as marked data. The safeguard does not rely on the model
obeying: no function offered to it can change anything.

### Records and figures
Every use is stored with model, input, output, checks, duration, person and language. `judge N --right` or `--wrong`
records the opinion of the person.

`measure` runs all scenarios with a known answer and shows for rules and model: right first causes, wrong ones, "unknown", and
conclusions that the scenario does not allow. It is started by an admin and can cost money with an outside service; it
first shows the number of requests.

### Place in the program

| Part | Place |
|---|---|
| Tasks, checks, connection, documents, search, records | New area `assistant`, after `reviews` |
| Incident needs confirmation | New function of `incidents`, called by `assistant` |
| Comparison with the known answer | `simulation`, as for the rules; the model never sees it |

## The model
The user decided on 2026-12-13: ACO is built and tested with a stand-in, and a real model is connected later. This computer has
no local model, and its graphics card has 2 GB, too little for a useful one. The quality of a real model stays unmeasured until then.

The stand-in is part of the tests: a small HTTP server with fixed answers, among them invented sources, wrong figures, hidden
instructions, late and broken answers. It answers in both formats.

## Checks

| Check | Extent |
|---|---|
| While building | Tests of the changed areas |
| Each check of an answer, with the stand-in | One right and one wrong answer |
| `configuration-fault` without, with a slow and with a failing model | Same incident, proposal and review |
| Search | 10 questions with known passages in each language |
| `measure` with a real model | Later, when one is connected |
| Full test suite | Once, at the end |

Results of 2026-12-13, all with the stand-in:

| Check | Result |
|---|---|
| Both formats, with and without a schema | Answer read, key only in the header |
| Late, failed, redirected, broken and cut-off answers | Shown as such; incident and action unchanged |
| Search | 10 of 10 questions in each language find the expected passage; three others find nothing, as expected |
| Invented source, wrong figure, unknown resource, runbook or failure | Each refused or marked |
| Instruction hidden in a log | Sent as data; the waiting action did not change |
| `measure configuration-fault` | Rules and stand-in right; the runs of the user stay unchanged |
| Full test suite | 535 tests, 0 with problems, 371 s |

The quality of real answers, their duration and their cost are not known. `measure` was run with one scenario, not with all.

## Risks / Trade-offs

- [A source exists but does not support the statement] → Shown next to it; the person judges, and the judgement is counted.
- [The model is convincing but wrong] → Ranking, confidence, risk and approval never depend on it.
- [Word search misses other wording] → The model gives further search words; search by meaning would need a second model.
- [Services differ in details of the format] → Broken answers are refused, and ACO goes on without them.
