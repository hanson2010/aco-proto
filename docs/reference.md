# Reference

## Causes

| Score of the first cause | Meaning |
|---|---|
| 0.85 and more | Likely cause |
| 0.50 to 0.84 | A person has to confirm the cause |
| Below 0.50 | Cause unknown; the incident names the next check |

The score is not a probability.

The calculated cause of an incident whose cause a person has to confirm combines the score of each possible cause with
similar earlier incidents: closed ones with at least half of the alerts in common, whose cause a person confirmed or where
an action was verified. The more there are, the more they count; two with the same alerts count as much as the ranking. It
does not change the ranking or what ACO may do.

## Actions

| Tier of an action | Meaning |
|---|---|
| T1 | Runs without approval if its risk is low; on MEC equipment it becomes T2 |
| T2 | Always needs approval |
| T3 | Advice only, always for safety-critical resources |

| Risk of an action | Approval of T1 | Approval of T2 |
|---|---|---|
| Low | None | One supervisor |
| Medium | One supervisor | One supervisor |
| High | Two different supervisors | Two different supervisors |

The risk follows from the services that the action can interrupt and the flight load. `action` shows each
reason. If the risk rises after the approval so that more approvals are needed, the action waits for new ones.
No action runs while its cause is neither likely nor confirmed.

## Options

- `run --seed N` changes the random values; the same number always gives the same data.
- `run --real-time` runs as fast as real time. Without it, a run takes seconds, and a simulated week some minutes.
- `--run N` shows data of an earlier run. Without it, the latest run is used.
- `continue --minutes N` stops the run again after N simulated minutes.
- `request N RUNBOOK` asks for another runbook for incident N; the name is that of its file in
  `catalogue/runbooks/`, or of an accepted draft. `runbooks` lists all, `runbooks NAME` shows the steps, and `runbooks NAME --remove`
  takes back an accepted one.
- `noise` counts the alerts, incidents and messages of a run.
- `people` lists everybody with a role, `person NAME --remove` takes a role away, and `refusals` lists requests
  that a role did not allow.
- `reject N --reason TEXT` rejects an action; a work order is created instead.
- `clear RESOURCE --note TEXT` allows actions again on a resource after an undo step failed.
- `mode advice` lets ACO only give advice again.
- `review N --export FILE` writes the review to a new Markdown file.
- `receive FILE` takes events into a run, one JSON object in each line. They are stored, not analysed.
- `load --check` shows the changes without saving them.
- Loading a source again removes the entries that its files no longer contain. Load the sample airport again if it was
  loaded by an earlier version.
- Of more than four similar entries, `incident` and `review` show three and the number of the others.
- `--json` gives output for programs, with all entries.
- `--db FILE` uses another database than `data/aco.db`.
- `--help` after a command lists its options.

## Language

ACO uses the language of your system if it is Chinese or English, otherwise English. To change it:

```
python -m aco lang zh-CN
```

`--lang en` changes it for one command. The web interface has its own switch at the top right. To add a language, copy `aco/locales/en.json` to a file named
after the language, such as `de.json`, and translate the texts.
