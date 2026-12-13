"""The normal range of a metric at one time of day, and readings that stay outside it."""
import statistics
from dataclasses import dataclass

DAY, SLOT = 86400, 900  # a range applies to a quarter of an hour
BAD = 2


@dataclass(frozen=True)
class Range:
    low: float | None
    high: float | None
    usual: bool  # from earlier values; otherwise the fixed limit

    def outside(self, value):
        return self.low is not None and value < self.low or self.high is not None and value > self.high


def slot(at):
    return at // SLOT * SLOT


def normal_range(signals, run, resource, name, metric, at, settings, arrived):
    """None when there is neither enough history nor a fixed limit."""
    middle, around = slot(at) + SLOT // 2, round(settings["history.minutes_around"] * 60)
    values, days = [], 0
    for day in range(1, 0 if metric.fixed or run in settings["fixed_runs"] else round(settings["history.days"]) + 1):
        found = [item.value for item in signals.readings(run, resource, name, middle - day * DAY - around,
                                                         middle - day * DAY + around, arrived) if item.quality != BAD]
        values += found
        days += bool(found)
    if days >= settings["history.least_days"] and len(values) >= settings["history.least_values"]:
        median = statistics.median(values)
        deviation = 1.4826 * statistics.median(abs(value - median) for value in values)
        width = max(settings["history.width"] * deviation, metric.smallest_change)
        low, high, usual = median - width, median + width, True
    elif metric.limit is not None:
        low = high = metric.limit
        usual = False
    else:
        return None
    return Range(None if metric.abnormal == "high" else low, None if metric.abnormal == "low" else high, usual)


def lasting(readings, limits, seconds):
    """The first reading of a row that stays outside long enough, or None."""
    first, count = None, 0
    for reading in readings:
        if reading.quality == BAD:
            continue
        if limits(reading.at) is None or not limits(reading.at).outside(reading.value):
            first, count = None, 0
            continue
        first, count = first or reading, count + 1
        if count >= 2 and reading.at - first.at >= seconds:
            return first
    return None
