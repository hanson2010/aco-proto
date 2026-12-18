"""The collection point: asks the controllers and keeps the readings until ACO has them."""
import base64
import math
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor

from ..pkg import times
from ..pkg.errors import Refused, problem
from .answers import BadAnswer, Denied, NoValue
from .tables import PROTOCOLS

KEPT_S = 72 * 3600
TOGETHER = 5000  # stored readings that are handed over at once
AT_ONCE = 32  # controllers that are asked at the same time over the network


class Reader:
    """Reads the points of one table. send: hands one frame to the controller and returns its answer."""

    def __init__(self, table, send, record):
        self.table, self.send, self.record = table, send, record
        self.protocol, self.number = PROTOCOLS[table["protocol"]], 0
        self.place = None  # what each question needs besides its content, such as a session
        self.state = "answered"  # or silent, denied, broken
        self.seen = None  # the first exchange of the last read: question, answer, (point, raw value)

    def exchange(self, frame):
        """The only way to a controller. What does not read is refused and recorded."""
        if not self.protocol.only_reads(frame):
            self.record(self.table["controller"], frame.hex())
            raise Refused(problem("refused.only_reading", id=self.table["controller"]))
        return self.send(frame)

    def _ask(self, request, points):
        self.number = (self.number + 1) % self.protocol.NUMBERS
        opens = getattr(self.protocol, "place", None)
        try:
            if self.place is not None and opens and getattr(self.protocol, "over", lambda place: False)(self.place):
                self._begin_again()
            if self.place is None:
                self.place = opens(self.table, self.exchange) if opens else self.table["unit_id"]
            frame = self.protocol.frame(self.number, self.place, request)
            answer = self.exchange(frame)
            values = self.protocol.values(answer, frame, points)
        except (OSError, BadAnswer):
            if opens:
                self._begin_again()
            raise
        if getattr(self.protocol, "ONE_ANSWER", False):
            self._begin_again()
        found = [(point, raw) for point, raw in zip(points, values) if raw is not None]
        if self.seen is None:
            self.seen = frame, answer, found
        return found

    def _begin_again(self):
        """The next question begins with a new connection and login."""
        self.place = None
        getattr(self.send, "close", lambda: None)()

    def read(self, points):
        """Pairs of point and raw value, and whether the controller answered. Points without a value are left out."""
        found, answered, self.state, self.seen = [], not points, "answered", None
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
            except Denied:
                self.state = "denied"
                break
            except BadAnswer:
                self.state = "broken"
                continue
            except OSError:
                self.state = "silent"
                break  # the other questions would only wait as well
            answered = True
        return found, answered


class CollectionPoint:
    def __init__(self, readers, known, hand_over, buffer, run, start, at_once=False, show=None):
        """hand_over(run, events): returns False while ACO cannot be reached. buffer(): opens the buffer.

        at_once: ask all controllers at the same time, so that a silent one does not delay the others.
        show(exchanges): keeps the last exchange of each controller that answered."""
        self.readers, self.known, self.hand_over, self.buffer, self.show = readers, known, hand_over, buffer, show
        self.run, self.start, self.waits = run, start, False
        self.at_once = at_once and len(readers) > 1
        self.counters = {}  # (resource, metric) -> time and value of the last look at a counter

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
        due = [(reader, [point for point in reader.table["points"] if (at - self.start) % point["interval_s"] == 0])
               for reader in self.readers]
        due, found, seen = [(reader, points) for reader, points in due if points], [], []
        for (reader, _), (values, answered, spent) in zip(due, self._answers(due)):
            table = reader.table
            if reader.seen and self.show:
                seen.append({**exchange(reader, at), "run": self.run})
            metric = self.known[table["controller"]].get("answer_time")
            found += [reading(point, raw, at) for point, raw in self._rates(values, at)]
            if answered and metric and (at - self.start) % metric.interval == 0:
                found.append({"resource": table["controller"], "metric": "answer_time", "at": at,
                              "value": round(spent, 2), "unit": metric.unit, "quality": "good"})
        if seen and self.show:
            self.show(seen)
        return found

    def _answers(self, due):
        if not self.at_once or len(due) < 2:
            return [self._answer(*item) for item in due]
        with ThreadPoolExecutor(min(len(due), AT_ONCE)) as pool:
            return list(pool.map(lambda item: self._answer(*item), due))

    @staticmethod
    def _answer(reader, points):
        before = time.perf_counter()
        values, answered = reader.read(points)
        return values, answered, getattr(reader.send, "answer_ms", None) or (time.perf_counter() - before) * 1000

    def _rates(self, values, at):
        """A counter only grows. Its reading is the growth for each second since the last look, so the first look gives none,
        and neither does one that finds it lower, because it began again."""
        for point, raw in values:
            if not math.isfinite(raw):
                continue
            if point.get("counter"):
                if hasattr(raw, "quality"):
                    continue  # a growth cannot be calculated from it
                key = point["resource"], point["metric"]
                before, self.counters[key] = self.counters.get(key), (at, raw)
                if before is None or raw < before[1] or at <= before[0]:
                    continue
                raw = (raw - before[1]) / (at - before[0])
            yield point, raw

    def looks_before(self, since):
        """When the counters were last due before this time. A run that begins or goes on looks at them then."""
        return sorted({self.start + (since - self.start - 1) // point["interval_s"] * point["interval_s"]
                       for reader in self.readers for point in reader.table["points"] if point.get("counter")})

    def look(self, at):
        """Only remembers the counters."""
        for reader in self.readers:
            points = [point for point in reader.table["points"]
                      if point.get("counter") and (at - self.start) % point["interval_s"] == 0]
            if points:
                list(self._rates(reader.read(points)[0], at))


SHOWN_BYTES = 4096


def exchange(reader, at):
    """The first exchange of the last read, without logins, and the readings made of it."""
    question, answer, found = reader.seen
    secrets = _secrets(reader.table.get("access") or ("public" if reader.table["protocol"] == "SNMP" else None))
    return {"file": reader.table["file"], "at": at, "question": _shown(question, secrets), "answer": _shown(answer, secrets),
            "readings": [_shown_reading(point, raw, at) for point, raw in found if math.isfinite(raw)]}


def _shown_reading(point, raw, at):
    """A counter has no value of its own: ACO stores its growth between two looks."""
    found = {name: value for name, value in reading(point, raw, at).items() if name != "at"}
    return {**found, "address": point["address"], "raw": float(raw), "scale": point["scale"],
            **({"counter": True, "value": None} if point.get("counter") else {})}


def _secrets(access):
    """The parts of a login as they can appear in bytes: as text and as HTTP Basic."""
    if not access:
        return []
    parts = {access, *access.split(":", 1)[1:]} | ({base64.b64encode(access.encode()).decode()} if ":" in access else set())
    return sorted((part.encode() for part in parts if len(part) >= 3), key=len, reverse=True)


def _shown(data, secrets):
    """Hex text of at most SHOWN_BYTES bytes, logins hidden by as many stars, and the whole size."""
    for secret in secrets:
        data = data.replace(secret, b"*" * len(secret))
    return {"hex": data[:SHOWN_BYTES].hex(), "size": len(data)}


def reading(point, raw, at):
    """A value is bad outside its valid range, or if the controller says so."""
    value = round(raw * point["scale"], 6)
    low, high = point["valid"]
    return {"resource": point["resource"], "metric": point["metric"], "at": at, "value": value, "unit": point["unit"],
            "quality": getattr(raw, "quality", "good") if low <= value <= high else "bad"}
