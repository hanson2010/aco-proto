# Proposal

## Why

Two lessons from `docs/research/open-source-lessons.md` (1 and 2, from Industrial-AIOps):

- A candidate cause shows only what supports it. What argues against it, and resources that ACO ruled
  out, stay hidden, so a person cannot see why a resource is not the cause.
- ACO learns from confirmed causes (similar past incidents, accepted failure modes) but does not know
  whether a person judged the cause or only accepted what ACO ranked first. If people mostly agree
  without checking, ACO learns its own guesses.

## What Changes

- Each candidate cause lists the evidence against it, beside the evidence for it.
- Resources that the analysis considered and ruled out are listed with the reason, but only when
  readings show them normal, never because data is missing.
- Each confirmation records whether the person chose the first-ranked candidate, another candidate or
  a resource outside the list.
- A new figure: the share of confirmations that agreed with the first-ranked candidate, with a warning
  when it is unusually high.
- Similar past incidents state whether their cause was confirmed against or in agreement with the
  ranking, or not confirmed at all.

The ranking and the confidence do not change, so the expected results of the scenarios stay the same.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `incident-correlation`: evidence against each candidate, ruled-out resources, agreement recorded
  with each confirmation, and the origin of the cause of similar past incidents
- `improvement-figures`: the agreement figure

## Impact

- **Code:** `aco/incidents` (analysis, confirmation, figures), `aco/web/pages` (incident page and
  figures), the command line output of `aco incident`.
- **Database:** one column for the agreement in `incidents_incident`, added by an upgrade.
- **Texts:** new keys in both locale files.
- **Settings:** the share above which the agreement figure warns, and the number of confirmations it
  needs first.
