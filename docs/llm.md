# Documents and LLM support

Load documents and search them together with failure descriptions, runbooks and closed incidents:

```
python -m aco load-documents catalogue/documents
python -m aco ask "What tension should the belt have?"
```

Documents are `.md` or `.txt` files. Each starts with title, version, owner, date, language, the least role that may read it, and
whether it may be sent to an outside LLM; use the files in `catalogue/documents/`, which are invented, as a pattern.
A changed document needs a new version.

Without an LLM, `ask` lists the passages it found. To connect one, set environment variables; they take the place of the
settings below. The key is read only from `ACO_LLM_API_KEY`, and a settings file with a key in it is refused:

```
export ACO_LLM_FORMAT=claude
export ACO_LLM_BASE_URL=https://api.anthropic.com
export ACO_LLM_MODEL=claude-opus-5-5
export ACO_LLM_API_KEY=...
```

Other settings that differ from `catalogue/assistant.json` go into `catalogue/assistant.local.json`, which git does not keep.
Environment variables come first, then that file, then `assistant.json`. The tests never use them.

| Setting | Value |
|---|---|
| `format`, `ACO_LLM_FORMAT` | `chat-completions` for OpenAI and compatible services or local programs such as Ollama; `claude` for the Claude API |
| `base_url`, `ACO_LLM_BASE_URL` | Address without `/chat/completions` or `/v1/messages`, such as `http://localhost:11434/v1`; `null` switches the LLM off |
| `model`, `ACO_LLM_MODEL` | Name of the model |
| `form` | `schema` if the service can keep to a JSON schema, otherwise `json` |
| `outside` | `true` if the LLM runs outside the airport's systems |
| `seconds`, `queries` | Longest wait for an answer, and most additional queries for one task |

| Command | Result |
|---|---|
| `ask "QUESTION"` | An answer with its sources |
| `explain N` | A cause for incident N, with evidence for and against. If it differs from that of the rules, a person has to confirm the cause |
| `suggest N` | A runbook for incident N, or the draft of a new one. An admin always has to approve the action |
| `lessons --since DATE` | Drafts of preventive records from several closed incidents |
| `draft-report N`, `draft-report --since DATE` | Draft of a report; `--view business` or `--view technical` |
| `drafts N`, `accept-draft N`, `decline-draft N --reason TEXT` | Show, accept or decline a draft; `drafts N --export FILE` saves it |
| `answers N`, `judge N --right` or `--wrong` | Show an earlier answer, and record whether it was right. Later answers about the same resource see this judgement and the cause people confirmed |
| `measure --start` | Compare the LLM with the rules in all scenarios; without `--start` only the number of requests is shown |
| `assistant` | Settings, number of uses and kinds of data sent; `--off` switches the LLM off, `--on` on again |

ACO asks the LLM only when a person uses one of these commands. The LLM only suggests. ACO marks a statement as unsupported if its source does
not exist or does not contain its figures. It cannot check whether a source proves a statement, so compare them. An outside LLM
never receives names of people, the key, or documents that are not marked for it.
