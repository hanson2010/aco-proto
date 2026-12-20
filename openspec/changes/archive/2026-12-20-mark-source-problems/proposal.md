## Why

The data sources card on the maintenance page showed each controller's last exchange but nothing about what was wrong: a
controller that had stopped answering looked like the others, and values in alarm looked like normal ones.

## What Changes

- A controller that has not answered for three of its intervals, at least a minute, is marked on the card, its protocol and
  its file, with how long it has been silent.
- Values with an alarm that has not ended are marked in red with "alarm".
- Files with problems come first under their protocol; long addresses wrap so that values stay on one line.

## Impact

- `aco/web/views.py` (sources of the maintenance page), `aco/web/pages/pages.js`, `parts.js` (fold with a mark), texts.
