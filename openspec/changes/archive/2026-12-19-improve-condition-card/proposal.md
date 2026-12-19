# Proposal

## Why

The condition card on the maintenance page gives every watched machine three lines: name and value, a bar, and a line
with a link. With all 29 watched machines of the sample airport it fills the left column. It does not show the incident
that a decline or a crossed limit opened, and the side panel of a machine does not show its condition at all.

## What Changes

- The condition card lists only the machines that need a look: condition below 0.9, unknown for a reason other than standing still, an estimated time until
  the limit, or an open incident. Each takes one line: name, a short bar, the value and its incident; a second small line
  only for the reason or the time left. The others are counted in a fold that lists them in the same form.
- The side panel of a watched machine shows its condition: the value with its bar, each measure with its share, value,
  normal value and limit, the time until the limit or why none is given, the advice while it declines, and replaced
  parts. It replaces the link "details" of the card.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `operator-views`: the compact condition card and the condition in the side panel.

## Impact

- **Web:** the maintenance view adds the open incidents of each machine; the view of a resource adds its condition.
