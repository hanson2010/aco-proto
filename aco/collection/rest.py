"""Reading JSON over HTTP or HTTPS: Redfish, which servers speak, and any other REST interface. An address is path#pointer."""
from . import web


class Rest:
    KIND, NUMBERS = "http", 256
    only_reads = staticmethod(web.only_reads)

    def __init__(self, name, root):
        self.NAME, self.root = name, root

    def cells(self, point):
        path, sign, pointer = str(point.get("address")).partition("#")
        fits = web.PATH.fullmatch(path) and path.startswith(self.root) and sign and pointer.startswith("/")
        return [(path, pointer)] if fits and "form" not in point else None

    def questions(self, points):
        """Points of the same document are read together."""
        groups = {}
        for point in points:
            groups.setdefault(self.cells(point)[0][0], []).append(point)
        return list(groups.items())

    def place(self, table, exchange):
        return web.place(table)

    def frame(self, number, place, request):
        return web.frame(place, request, "application/json")

    def values(self, answer, sent, points):
        content = web.read_json(web.body(answer))
        return [web.number(web.at(content, self.cells(point)[0][1])) for point in points]


REDFISH, REST = Rest("Redfish", "/redfish/v1/"), Rest("REST", "/")
