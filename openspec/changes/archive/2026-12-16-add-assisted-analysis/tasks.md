# Tasks

## 1. Knowledge search, without a model

- [x] 1.1 Load documents with their details and versions; verify a refused file, a new version, and that earlier answers keep theirs
- [x] 1.2 Search documents, failure descriptions, runbooks and closed incidents; verify 10 questions in each language, with Chinese words of two characters
- [x] 1.3 Respect roles; verify that a viewer is told that no answer is available to this role

## 2. Connection and checks

- [x] 2.1 Connect a model over HTTP; in both formats; verify with the stand-in: right, late, broken and missing answers
- [x] 2.2 Offer read-only queries with the rights of the person; verify that none can change a record and that a failed query is shown as failed
- [x] 2.3 Check sources, figures and names; verify an invented record, a wrong figure and an unknown runbook
- [x] 2.4 Control what is sent; verify that names, keys and documents not marked as shareable are never in a request
- [x] 2.5 Record every use and the judgement; verify both

## 3. Tasks of the model

- [x] 3.1 `explain`; verify the same cause, a different cause, an unknown cause and an unchanged ranking
- [x] 3.2 `ask`; verify a known answer, no answer, different sources, and a Chinese question on an English document
- [x] 3.3 `suggest`; verify that an admin is always needed, that a draft runbook is checked, and that safety-critical equipment gets only advice
- [x] 3.4 `lessons`; verify a draft from three incidents, and that a declined one is not offered again
- [x] 3.5 `draft-report`; verify the same figures in both views, and a refused wrong figure
- [x] 3.6 Treat text as data; verify an instruction hidden in a log

## 4. Completion

- [x] 4.1 Compare with the rules by `measure`; verify it with the stand-in
- [x] 4.2 Run the checks named in design.md; verify their results and state them there
- [x] 4.3 Upgrade a database of the previous version; verify its records are kept
- [x] 4.4 Update README, `docs/architecture.md` and the survey; verify each command runs as written
