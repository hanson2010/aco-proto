# Proposal

## Why

The airport operations centre (APOC) needs one picture of the airport on its video wall, for technical and business
people at the same time, read from a distance and without anybody using it. The pages of ACO are made for one person at a
desk: hover tips, folds, a side panel and small text.

## What Changes

- A page `#/wall` without menu that fills the browser window and never scrolls; the browser runs full screen on the ACO
  computer and the wall shows the window. Sizes follow the height of the window.
- A centred top line: ACO, the airport time, the run, and whether ACO may act or only advises. After 10 seconds without an answer it shows how long there
  has been no data, in amber, and after 30 seconds in red and larger.
- Left, "What is broken": counts of failing and at-risk IT and MEC equipment and of what stopped sending data, power supplies near their limit, then the open
  incidents by priority with cause, owner and age, and the services and flights each one hurts. Below them the actions that
  wait for a decision, the work on site (open work orders, maintenance going on now), and the next 24 hours: maintenance,
  inspections and worn machines. Without incidents it says so and names the last one closed.
- Middle, the plan of the airport by the state of its equipment, with a mark for each open incident, and below it, in the
  room the plan leaves, the passengers departing and arriving in each quarter hour of the next three hours.
- Right, three cards, also when nothing is wrong: every service with its downtime this month, the traffic and the
  passengers of the next hour. Each card answers one question, the incident number linking them to the left: which services suffer
  (state, downtime this month against what the target allows, incident), which flights are hit (counts, then the next
  flights at risk with gate, step and incident), where passengers are squeezed (the most crowded areas against their
  limit, with queue time).
- Bottom, "Latest changes": a slow marquee of the last 10 changes, newest first: incidents opened, taken, raised, escalated or
  closed, actions, fire alarms, maintenance, flight changes. A change of the last minute is highlighted. It stands still
  when everything fits or when the computer asks for less motion.
- The wall reloads itself when ACO was started again; lists show what fits and "and N more".

## Capabilities

### New Capabilities

- `video-wall`: the page for the wall of the operations centre.

### Modified Capabilities

None.

## Impact

- **Web:** a view `wall` (the overview's data, the incident of each flight, and the last changes); a page without
  menu; incident marks on the plan.
- **Access:** unchanged: the page is served only to this computer, as every page.
