## Why

An incident opens on its own page only by clicking its line in a list, and nothing showed that the line opens a page or
why it is worth opening. The second open incident was also drawn in the business form, since the list passed its place
as the view.

## What Changes

- Lines that open a page (incidents, reviews) end with › and are highlighted on pointing.
- The line of an open incident says what waits inside: actions to decide, the cause to confirm, open work orders, or
  that it is ready to close. A review line says how many lessons wait.
- Actions and work orders name their incident as a link with ›.
- With one open incident, the list says what its page holds.

## Impact

- `aco/web/views.py`, `aco/web/pages/parts.js`, `aco/web/pages/pages.js`, `aco/web/pages/app.css`, texts.
