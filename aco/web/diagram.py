"""The failure path of an incident as boxes in columns: the cause first, then everything in the order in which it is affected."""

ALIKE = 4  # so many resources of one type with the same connections become one box
MOST = 24  # with more boxes, resources without a state are left out


def diagram(paths, types, services, cause, states, alone=()):
    """types: resource -> type; services: types of airport services, which stand in the last column; states: resource -> state, of everything the incident is about; alone: what always gets a box of its own.

    Returns boxes (resources, state, column, row) and edges between their numbers. `left_out` counts the resources on the way
    that are not shown, `apart` names what the cause cannot reach.
    """
    reach = paths.affected(cause)
    shown = {cause} | {there for target in states if target in reach for _, there in reach[target]}
    edges = {(here, there) for here in shown for there in paths.direct(here) if there in shown}
    shown, edges = _with_alike(paths, types, shown, edges, reach, cause)
    edges = _shortened(_without_circles(cause, edges))
    boxes, links = _boxes(types, shown, edges, states, cause, alone)
    left_out = 0
    if len(boxes) > MOST:
        marked = {one for one in shown if one in states} | {cause}
        left_out, shown = len(shown - marked), marked
        boxes, links = _boxes(types, shown, _direct(reach, marked, cause), states, cause, alone)
    columns = _columns(len(boxes), links, {number for number, members in enumerate(boxes) if types[members[0]] in services})
    rows = _rows(columns, links)
    return {"boxes": [{"resources": members, "state": states.get(members[0]), "column": columns[number], "row": rows[number]}
                      for number, members in enumerate(boxes)],
            "edges": sorted(links), "left_out": left_out, "apart": sorted(set(states) - shown)}


def _with_alike(paths, types, shown, edges, reach, cause):
    """A path to a service goes through one display. The other displays with the same connections belong to the picture too."""
    before, after = _sides(edges)
    found, added = set(shown), set(edges)
    for one in shown - {cause}:
        if not after.get(one) or not before.get(one):
            continue
        peers = set.intersection(*(paths.direct(here) for here in before[one])) & set(reach)
        for other in peers - shown:
            if types[other] == types[one] and after[one] <= paths.direct(other):
                found.add(other)
                added |= {(here, other) for here in before[one]} | {(other, there) for there in after[one]}
    return found, added


def _sides(edges):
    before, after = {}, {}
    for here, there in edges:
        before.setdefault(there, set()).add(here)
        after.setdefault(here, set()).add(there)
    return before, after


def _without_circles(start, edges):
    """Leaves out the edges that lead back to a resource on the way to them."""
    after, kept, done, way = _sides(edges)[1], set(), set(), []

    def visit(here):
        way.append(here)
        for there in sorted(after.get(here, ())):
            if there in way:
                continue
            kept.add((here, there))
            if there not in done:
                visit(there)
        way.pop()
        done.add(here)

    visit(start)
    return kept


def _shortened(edges):
    """Leaves out an edge when a longer way leads to the same place, so that the picture shows the order."""
    after, below = _sides(edges)[1], {}

    def reach(here):
        if here not in below:
            below[here] = set().union(*({there} | reach(there) for there in after.get(here, ())))
        return below[here]

    return {(here, there) for here, there in edges
            if not any(there in reach(other) for other in after[here] if other != there)}


def _direct(reach, marked, cause):
    """From each marked resource to the next one on the shortest way from the cause."""
    found = set()
    for one in marked - {cause}:
        before = [there for _, there in reach[one][:-1] if there in marked]
        found.add((before[-1] if before else cause, one))
    return found


def _boxes(types, shown, edges, states, cause, alone):
    before, after = _sides(edges)
    groups = {}
    for one in sorted(shown):
        key = (types[one], states.get(one), frozenset(before.get(one, ())), frozenset(after.get(one, ())))
        groups.setdefault(one if one == cause or one in alone else key, []).append(one)
    boxes = [part for members in groups.values()
             for part in ([members] if len(members) >= ALIKE else [[one] for one in members])]
    boxes.sort(key=lambda members: (members[0] != cause, members[0]))
    place = {one: number for number, members in enumerate(boxes) for one in members}
    return boxes, {(place[here], place[there]) for here, there in edges}


def _columns(count, links, ends):
    before, found = _sides(links)[0], {}

    def column(box):
        if box not in found:
            found[box] = max((column(other) + 1 for other in before.get(box, ())), default=0)
        return found[box]

    last = max(map(column, range(count)))
    last += last in {found[box] for box in range(count) if box not in ends}  # only services stand there
    return [last if box in ends else found[box] for box in range(count)]


def _rows(columns, links):
    """Orders each column by the middle of its neighbours, a few times in both directions, so that few edges cross."""
    before, after = _sides(links)
    order = {}
    for box, column in enumerate(columns):
        order.setdefault(column, []).append(box)
    place = {box: (row + 0.5) / len(boxes) for boxes in order.values() for row, box in enumerate(boxes)}
    for sides, sequence in ((before, sorted(order)), (after, sorted(order, reverse=True))) * 4:
        for column in sequence:
            boxes = order[column]
            middle = {box: sum(place[other] for other in sides[box]) / len(sides[box]) if sides.get(box) else place[box]
                      for box in boxes}
            boxes.sort(key=lambda box: (middle[box], box))
            place |= {box: (row + 0.5) / len(boxes) for row, box in enumerate(boxes)}
    return [order[column].index(box) for box, column in enumerate(columns)]
