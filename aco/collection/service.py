"""What other areas and the command line may use of the collection."""
from pathlib import Path

from ..pkg import times
from ..pkg.errors import Refused, problem
from .network import Inbox, Network
from .point import Collector, Reader
from .store import Buffer, Store
from .tables import PROTOCOLS, network_address, read_tables


class Collection:
    def __init__(self, database, catalogue, graph, signals, create=False):
        self.signals, self.people, self.catalogue = signals, graph.people, Path(catalogue)
        self.database, self.store = database, Store(database, create=create)
        self.buffer_file = Path(database).with_name(Path(database).stem + "-buffer.db")
        self._buffer, self.certificates = None, self.catalogue / "certificates"

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.close()

    def close(self):
        if self._buffer:
            self._buffer.close()
        self.store.close()

    # --- tables

    def load(self, person, folder=None):
        """Replaces all tables, or none when anything is wrong with one of them."""
        person = self.people.need(person, "data", "load-points", folder)
        tables = read_tables(folder or self.catalogue / "points", self.signals, self.certificates)
        self.store.replace(tables, person, times.stamp(times.utc_now()))
        return tables

    def tables(self):
        return self.store.tables()

    def refusals(self):
        return [dict(row) for row in self.store.rows("SELECT * FROM collection_refusal ORDER BY number")]

    @staticmethod
    def address(table):
        return network_address(table["address"])

    # --- collecting

    def buffer(self):
        """The file is made when the connection is lost for the first time."""
        if self._buffer is None:
            self._buffer = Buffer(self.buffer_file)
        return self._buffer

    def way(self):
        """The switch that connects ACO, or None. When nothing at all arrives, it is named and not each silent controller."""
        return next((name for name, item in sorted(self.signals.resources.items()) if item["fields"].get("connects_aco")), None)

    def sources(self, tables):
        """What is read through these tables, as one source."""
        found = set()
        for table in tables:
            found.update([table["controller"]] if "answer_time" in self.signals.known[table["controller"]] else [],
                         (point["resource"] for point in table["points"]))
        return [{"covers": ["metric"], "resources": sorted(found), "point": self.way(), "state": "readable"}] if found else []

    def point(self, run, start, tables, send=None, hand_over=None):
        """send(table): the way to its controller, otherwise the network. hand_over: otherwise directly to ACO."""
        ways = [send(table) for table in tables] if send else self._ways(tables)
        readers = [Reader(table, way, self._refused) for table, way in zip(tables, ways)]
        return Collector(readers, self.signals.known, hand_over or self.signals.take, self.buffer, run, start,
                               at_once=send is None, show=self._show)

    def _show(self, exchanges):
        self.store.keep_exchanges(exchanges)

    def exchanges(self, run):
        return self.store.exchanges(run)

    def _ways(self, tables):
        """The way over the network to each controller. What sends by itself gets an address to send to."""
        found = []
        for table in tables:
            protocol = PROTOCOLS[table["protocol"]]
            try:
                found.append(Inbox(self.address(table)) if protocol.KIND == "push" else
                             Network(table, protocol, self.certificates))
            except OSError:
                for way in found:
                    way.close()
                raise Refused(problem("refused.port_used", address=table["address"])) from None
        return found

    def _refused(self, controller, request):
        with Store(self.database) as store:  # controllers are asked in threads of their own
            store.refuse(times.stamp(times.utc_now()), controller, request)

    def begin(self, person, now):
        """A run of its own for readings in real time. They are stored, not analysed."""
        self.people.need(person, "data", "collect")
        tables = self.tables()
        if not tables:
            raise Refused(problem("refused.no_tables"))
        run = self.signals.start_run(now)
        self.signals.take(run, [{"kind": "source", "source": f"equipment {number}", "at": times.text(now), **source}
                                for number, source in enumerate(self.sources(tables), 1)])

        def hand_over(to, events):
            if to == run:
                self.signals.move_clock(run, max(now, int(times.utc_now().timestamp())))
            self.signals.take(to, events)

        point = self.point(run, now, tables, hand_over=hand_over)
        point.waits = self.buffer_file.exists()  # left from an earlier start
        return point
