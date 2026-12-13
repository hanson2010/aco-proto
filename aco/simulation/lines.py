"""Changes between lines of equipment: which parts run, and whose baggage they carry."""

RUNS, MOVES, STOPS = 30, 60, 120  # seconds after a change began: the other line runs, has the baggage, this one stops


class Lines:
    def __init__(self, graph, resources):
        self.graph, self.resources = graph, resources
        self.changes = []  # (time, line that starts, line that stops)
        self.parts, self.line = {}, {}

    def of(self, line):
        """The parts of a line, in their order."""
        if line not in self.parts:
            self.parts[line] = self.graph.parts(line)
            self.line |= dict.fromkeys(self.parts[line], line)
        return self.parts[line]

    def change(self, at, start, stop):
        self.of(start), self.of(stop)
        self.changes = [*self.changes, (at, start, stop)]  # a copy for a rehearsal keeps its own list

    def replacement(self, line):
        """The line that replaces this one now, or None."""
        latest = next((item for item in reversed(self.changes) if line in item[1:]), None)
        return latest[1] if latest and latest[2] == line else None

    def runs(self, resource, at):
        found = self.resources[resource]["status"] != "standby"
        for began, start, stop in self.changes:
            if self.line.get(resource) == start and at >= began + RUNS:
                found = True
            elif self.line.get(resource) == stop and at >= began + STOPS:
                found = False
        return found

    def carries(self, resource, at):
        """The resource whose usual baggage this one has, or None when it has none."""
        found = resource if self.resources[resource]["status"] != "standby" else None
        for began, start, stop in self.changes:
            if at < began + MOVES:
                continue
            if self.line.get(resource) == start:
                found = self.carries(self.parts[stop][self.parts[start].index(resource)], began)
            elif self.line.get(resource) == stop:
                found = None
        return found
