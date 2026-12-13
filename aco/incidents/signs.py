"""What a metric shows at one time: slowly or suddenly worse, outside its range, normal, or missing."""
import bisect
import statistics

from . import wear
from .normals import LATE
from .ranges import BAD, normal_range
from .wear import DAY, HOUR

QUARTER, STEP = 900, 300  # a jump is looked for between two quarters of an hour
BEFORE = 6 * HOUR
ENOUGH = 3  # readings on both sides of a jump


class Signs:
    def __init__(self, signals, normals, settings):
        self.signals, self.normals, self.settings = signals, normals, settings

    def of(self, run, resource, name, now, seen=False):
        """seen: the metric was slowly getting worse before, which only ends when it is clearly closer to normal."""
        metric = self.signals.known[resource][name]

        def read(one, since, until):
            return self.signals.readings(run, resource, one, since, until, now)

        latest = [item.value for item in read(name, now - LATE * metric.interval, now) if item.quality != BAD]
        if not latest:
            return _state("missing")
        return self._worn(run, resource, name, metric, now, read, seen) if metric.wear else \
            self._plain(run, resource, name, metric, now, latest)

    def _plain(self, run, resource, name, metric, now, latest):
        limits, value = normal_range(self.signals, run, resource, name, metric, now, self.settings, now), \
            statistics.median(latest)
        if limits is None:
            return _state("missing")
        low = limits.low is not None and value < limits.low
        return _state("outside" if limits.outside(value) else "normal", value, limits.low if low or limits.high is None
                      else limits.high)

    def _worn(self, run, resource, name, metric, now, read, seen):
        normal = self.normals.normal(run, resource, name, metric, now)
        if normal is None:
            return _state("missing")
        series = wear.Series(read, metric, name, max(now - DAY, self.normals.since(run, resource)), now)
        times = [at for at, _, _ in series.found]
        worse = [series.sign * (value - wear.expected(normal, load)) for _, load, value in series.found]

        def between(since, until):
            return worse[bisect.bisect_right(times, since):bisect.bisect_right(times, until)]

        last = between(now - max(STEP, ENOUGH * metric.interval), now)
        if not last:  # it stands still
            return _state("missing")
        least, present, day = wear.clear(metric, normal), statistics.median(last), statistics.median(worse)
        usual = wear.expected(normal, series.found[-1][1])
        if present >= least and _jumped(between, present, least, now):
            return _state("suddenly", usual + series.sign * present, usual)
        slowly = day >= least / (4 if seen else 2)
        return _state("slowly" if slowly else "normal", usual + series.sign * (day if slowly else present), usual)


def _jumped(between, present, least, now):
    """Whether at least half of the change came at once within the last hours, from close to normal."""
    for at in range(now - STEP, now - BEFORE, -STEP):
        before, after = between(at - QUARTER, at), between(at, min(now, at + QUARTER))
        if (min(len(before), len(after)) >= ENOUGH
                and statistics.median(after) - statistics.median(before) >= max(least, present / 2)
                and statistics.median(between(at - BEFORE, at)) < present / 3):
            return True
    return False


def _state(state, value=None, normal=None):
    return {"state": state, "value": None if value is None else round(value, 2),
            "normal": None if normal is None else round(normal, 2)}
