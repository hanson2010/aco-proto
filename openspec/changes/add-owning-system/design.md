## Context

A resource has a type, a location and a team. `PART_OF` says which resource it is a physical part of, for example a conveyor of a
line. The card on the overview is built in `board()` in `aco/web/pages/pages.js`, by domain (IT, MEC) and type.

## Goals / Non-Goals

Goals: show one type across all systems, and one system across its types, with states; keep the present card as it is by default.
Non-goals: a new page or view; a state, availability or alert of a system; contracts and contractors; a filter by location, which the
plan covers; systems as a choice for messages; a scenario for security screening.

## Decisions

1. **A property, not a resource.** A system as a resource would need a state, a place on the overview and relations to hundreds of
   devices, and would appear in failure paths, although a system does not fail as one thing. `PART_OF` keeps its physical meaning.
2. **A key with a name in both languages.** `catalogue/systems.json` maps a key such as `perimeter-alarm` to its name; its order is
   the order on the page. A resource states the key in `system`. The team is free text in two languages, which cannot be grouped safely.
3. **At most one system.** It says who owns the device. What else uses it is already told by the relations: a switch of the network
   that serves cameras belongs to the network.
4. **Optional.** Real data will have gaps. They show as the last group, "No system", and do not block loading. Places and airport
   services cannot have one.
5. **Stored in the content of the resource**, which is JSON, so the schema stays and history and conflicts of sources work as for
   other properties.
6. **By system, IT and MEC are not apart.** A system such as the perimeter alarm has fence controllers, fence sections and cameras;
   seeing them together is the point. Inside a group, resources follow the order of types that the card uses today.
7. **The group in the side panel** extends the list of resources that the panel can already show, so that back, forward and the
   panel kept by each page work without more. States are read anew with the page.
8. **The choice of grouping** stays while the page is loaded, like the choice in the data sources. It is not a setting of the person.

## Sample airport

| System | Key | Cameras | Where |
|---|---|---|---|
| Video surveillance 安防监控系统 | `video-surveillance` | 5 (as today) | Halls, baggage reclaim, piers |
| Perimeter alarm 围界报警系统 | `perimeter-alarm` | 4 (as today) | Perimeter |
| Security screening 安检弱电系统 | `security-screening` | 3 (new) | Departures hall |
| Panoramic surveillance 全景监控系统 | `panoramic-surveillance` | 2 (new) | East and west pier |

The nine cameras keep their recorder and identifiers, so `camera-offline` keeps its result. The five new ones get a second
recorder with its own measuring points, and their place on the plans. All other IT components and MEC equipment get the system they
belong to: network, flight displays, baggage handling, access control, building control, power supply and so on. The names are
common ones, the numbers are invented; nothing is taken from a real airport.

## Risks / Trade-offs

- Five more resources change counts and perhaps picture-like checks in tests and documents; they are updated, not removed.
- "System" also stands for IT and MEC in the choice of messages. The new texts therefore always say "owning system" (所属系统).
- The scope excludes scenarios for security screening. ACO reads only the state of these cameras, and no scenario is added.
