"""Slow wear: the normal value for the present load, steady declines, condition and time left. Only calculations."""
import bisect
import statistics
from collections import defaultdict

HOUR, DAY = 3600, 86400
LEARN_DAYS, LEAST_DAYS = 7, 3  # the normal value is fixed after the first, and used after the second
LEAST_HOURS = 12  # of a day, with running equipment
SEEN_DAYS = 8
BAD = 2
MOST_AT_ONCE = 0.6  # of a rise within 12 hours


def spread(values):
    middle = statistics.median(values)
    return 1.4826 * statistics.median(abs(value - middle) for value in values)


def hour_of(at):
    """A reading belongs to the full hour that follows it."""
    return -(-at // HOUR) * HOUR


class Series:
    """Good readings of one metric while the equipment ran, each with its load."""

    def __init__(self, read, metric, name, since, until):
        """read(name, since, until): the readings of a metric of the resource."""
        wear, sign = metric.wear, -1 if metric.abnormal == "low" else 1
        self.sign = sign
        running = wear.get("running")
        before = HOUR  # the load may be read less often
        load = self._known(read, wear.get("load"), since - before, until)
        runs = self._known(read, running and running["metric"], since - before, until)
        self.found = []  # (time, load, value)
        for item in read(name, since, until):
            if item.quality == BAD or runs[0] and not (self._at(runs, item.at) or 0) > running["above"]:
                continue
            present = self._at(load, item.at) if wear.get("load") else 0
            if present is not None:
                self.found.append((item.at, present, item.value))
        self.stood = bool(runs[0]) and not self.found and (metric.calculated or bool(read(name, since, until)))

    @staticmethod
    def _known(read, name, since, until):
        found = [(item.at, item.value) for item in read(name, since, until) if item.quality != BAD] if name else []
        return [item[0] for item in found], [item[1] for item in found]

    @staticmethod
    def _at(known, at):
        times, values = known
        place = bisect.bisect_right(times, at) - 1
        return values[place] if place >= 0 and at - times[place] <= HOUR else None


def learn(series):
    """The straight line of the values over the load, or None with fewer than LEAST_DAYS days."""
    found = series.found
    days = len({at // DAY for at, _, _ in found})
    if not found or (found[-1][0] - found[0][0]) < (LEAST_DAYS - 0.1) * DAY or days < LEAST_DAYS:
        return None
    loads, values = [load for _, load, _ in found], [value for _, _, value in found]
    middle, width = statistics.fmean(loads), statistics.pvariance(loads)
    mean = statistics.fmean(values)
    slope = sum((load - middle) * (value - mean) for load, value in zip(loads, values)) / len(found) / width \
        if width > 1e-9 else 0
    normal = {"level": mean - slope * middle, "per_load": slope, "load": statistics.median(loads)}
    rest = [(at, value - expected(normal, load)) for at, load, value in found]
    return {**normal, "scatter": spread([value for _, value in rest]),
            "hourly": spread(list(by_hour(rest).values())), "readings": len(found)}


def expected(normal, load):
    return normal["level"] + normal["per_load"] * load


def by_hour(pairs):
    hours = defaultdict(list)
    for at, value in pairs:
        hours[hour_of(at)].append(value)
    return {hour: statistics.median(values) for hour, values in hours.items()}


def excess(series, normal):
    """How much worse than normal, for each hour, always positive when worse."""
    return by_hour([(at, series.sign * (value - expected(normal, load))) for at, load, value in series.found])


def days(hours, now):
    """The median of each of the last days, the newest first. None for a day with too few hours."""
    found = []
    for day in range(SEEN_DAYS):
        values = [hours[hour] for hour in range(now - (day + 1) * DAY + HOUR, now - day * DAY + 1, HOUR) if hour in hours]
        found.append(statistics.median(values) if len(values) >= LEAST_HOURS else None)
    return found


def clear(metric, normal):
    """From here on a change is clearly more than the usual scatter."""
    return max(4 * normal["hourly"], metric.wear["rise_share"] * abs(expected(normal, normal["load"])))


def steady(found, recent, least):
    """A decline: clearly worse today, already visible two days before, worse on every day, and still clearly rising,
    not by a single jump."""
    newest = found[:4]
    return (None not in newest and recent is not None and min(newest[0], recent) >= least
            and min(newest[1], newest[2], newest[0] - newest[2]) >= least / 2
            and newest[0] - newest[1] >= (newest[0] - newest[2]) / 4 and newest[0] > newest[1] > newest[2] > newest[3])


def jumped(hours, now):
    """Whether most of the rise of the last 4 days came within 12 hours. This is a jump, not wear."""
    six = [[hours[hour] for hour in range(now - (place * 6 + 5) * HOUR, now - place * 6 * HOUR + 1, HOUR) if hour in hours]
           for place in range(16)]
    six = [statistics.median(values) if values else None for values in six]
    early = [value for value in six[12:] if value is not None]
    if six[0] is None or not early:
        return False
    rises = [newer - older for newer, older in zip(six, six[2:]) if None not in (newer, older)]
    return max(rises, default=0) > MOST_AT_ONCE * (six[0] - min(early))


def declines(hours, now, least):
    """Whether the excess of the last days shows slow wear."""
    last = recent(hours, now)
    return last is not None and last >= least and steady(days(hours, now), last, least) and not jumped(hours, now)


def recent(hours, now):
    values = [hours[hour] for hour in range(now - 5 * HOUR, now + 1, HOUR) if hour in hours]
    return statistics.median(values) if len(values) >= 3 else None


def days_of_decline(found, least):
    """For how many days the value has been getting worse without a break."""
    count = 0
    while count + 1 < len(found) and found[count + 1] is not None and found[count] > found[count + 1] \
            and found[count] > least / 4:
        count += 1
    return count


def time_left(found, room, least):
    """(earliest, latest) in days until the limit, or None when there is too little data. latest can be None.

    Earliest: the fastest rise so far, half as fast again, and still getting faster as it did. Latest: the slowest.
    """
    known = days_of_decline(found, least)
    if known < LEAST_DAYS:
        return None
    rates = [(found[0] - found[day]) / day for day in range(2, known + 1)]
    newer = (found[0] - found[2]) / 2
    older = found[4] if len(found) > 4 and found[4] is not None else 0
    faster = max(0, (newer - (found[2] - older) / 2) / 2)
    ahead = room - statistics.median(rates) / 2  # the newest median is half a day old
    near, far = max(0, ahead - least / 2), max(0, ahead + least / 2)
    rate = 1.5 * (max(*rates, newer) + faster)
    earliest = near / rate if not faster else ((rate**2 + 3 * faster * near) ** 0.5 - rate) / (1.5 * faster)
    slowest = min(rates) * 0.67
    return earliest, far / slowest if slowest > 0 else None
