# Tasks

## 1. Owning system of a resource

- [x] 1.1 `catalogue/systems.json` and its check on start; verify that a missing name or a bad key is refused
- [x] 1.2 Property `system` when loading; verify an unknown system, a place with a system, a device without one, history and
      conflicting sources
- [x] 1.3 `show` and `find --system`, also as JSON; verify that an unknown system is refused with the list of systems

## 2. Sample airport

- [x] 2.1 System for each IT component and MEC equipment in `tools/make_sample.py`; verify that none is without one
- [x] 2.2 Five cameras and a second recorder with relations, measuring points, usual values and places on the plans; run the tool again
- [x] 2.3 New cameras send data in `camera-offline`; verify that its incident, cause and work order stay the same

## 3. Technical view

- [x] 3.1 Owning system in the data of the pages and in the side panel of a resource
- [x] 3.2 Choice of grouping on the card, with filter, fold and "No system"; verify equal counts in both groupings
- [x] 3.3 Group in the side panel, by system or by type, with states, back and forward; verify the update during a run

## 4. Texts and documents

- [x] 4.1 Texts in English and Chinese, help on the card and in the model of the airport
- [x] 4.2 `docs/data.md`, `docs/guide.md`, `docs/requirements/airport-systems.md`; counts of resources where documents state them

## 5. Completion

- [x] 5.1 `python -m tests --all`
- [x] 5.2 Look at the pages in Chrome on a local server in both languages, with `camera-offline`; the business view is as before
