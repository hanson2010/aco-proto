"""The collection point: asks the controllers and keeps the readings until ACO has them."""
import math
import sqlite3
import time

from ..pkg import times
from ..pkg.errors import Refused, problem
from .answers import BadAnswer, NoValue
from .tables import PROTOCOLS

KEPT_S = 72 * 3600
TOGETHER = 5000  # stored readings that are handed over at once


class Reader:
    """Reads the points of one table. send: hands one frame to the controller and returns its answer."""

    def __init__(self, table, send, record):
        self.table, self.send, self.record = table, send, record
        self.protocol, self.number = PROTOCOLS[table["protocol"]], 0

    def exchange(self, frame):
        """The only way to a controller. What does not read is refused and recorded."""
        if not self.protocol.only_reads(frame):
            self.record(self.table["controller"], frame.hex())
            raise Refused(problem("refused.only_reading", id=self.table["controller"]))
        return self.send(frame)

    def _ask(self, request, points):
        self.number = (self.number + 1) % self.protocol.NUMBERS
        frame = self.protocol.frame(self.number, self.table["unit_id"], request)
        return zip(points, self.protocol.values(self.exchange(frame), frame, points))

    def read(self, points):
        """Pairs of point and raw value, and whether the controller answered. Points without a value are left out."""
        found, answered = [], not points
        for request, group in self.protocol.questions(points):
            try:
                found += self._ask(request, group)
            except NoValue:
                for single, (point,) in (self.protocol.questions([point])[0] for point in group if len(group) > 1):
                    try:
                        found += self._ask(single, [point])
                    except NoValue:
                        continue
                    except (OSError, BadAnswer):
                        break
            except BadAnswer:
                continue
            except OSError:
                break  # the other questions would only wait as well
            answered = True
        return found, answered


class CollectionPoint:
    def __init__(self, readers, known, hand_over, buffer, run, start):
        """hand_over(run, events): returns False while ACO cannot be reached. buffer(): opens the buffer."""
        self.readers, self.known, self.hand_over, self.buffer = readers, known, hand_over, buffer
        self.run, self.start, self.waits = run, start, False

    def step(self, at):
        """Reads what is due and delivers it, then what waits. Returns the number of new readings."""
        events = self._read(at)
        if events and not self._hand_over(self.run, events):
            self.buffer().keep(self.run, events, at - KEPT_S)
            self.waits = True
            return len(events)
        if self.waits:
            self.deliver()
        return len(events)

    def deliver(self):
        """Hands over the stored readings, the oldest first. Nothing is lost when this ends halfway."""
        buffer = self.buffer()
        for run in buffer.runs():
            while readings := buffer.oldest(run, TOGETHER):
                if not self._hand_over(run, readings):
                    self.waits = True
                    return
                buffer.remove(readings)
        self.waits = False

    def _hand_over(self, run, readings):
        try:
            return self.hand_over(run, [{"kind": "metric", "source": "equipment", **item, "at": times.text(item["at"])}
                                        for item in readings]) is not False
        except (sqlite3.OperationalError, Refused):  # its database is missing or busy
            return False

    def _read(self, at):
        found = []
        for reader in self.readers:
            table = reader.table
            points = [point for point in table["points"] if (at - self.start) % point["interval_s"] == 0]
            metric = self.known[table["controller"]].get("answer_time")
            if not points:
                continue
            before = time.perf_counter()
            values, answered = reader.read(points)
            spent = getattr(reader.send, "answer_ms", None) or (time.perf_counter() - before) * 1000
            found += [reading(point, raw, at) for point, raw in values if math.isfinite(raw)]
            if answered and metric and (at - self.start) % metric.interval == 0:
                found.append({"resource": table["controller"], "metric": "answer_time", "at": at,
                              "value": round(spent, 2), "unit": metric.unit, "quality": "good"})
        return found


def reading(point, raw, at):
    value = round(raw * point["scale"], 6)
    low, high = point["valid"]
    return {"resource": point["resource"], "metric": point["metric"], "at": at, "value": value, "unit": point["unit"],
            "quality": "good" if low <= value <= high else "bad"}
