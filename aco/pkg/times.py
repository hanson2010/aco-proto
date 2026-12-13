"""Times are stored in UTC and shown with the fixed offset of the airport."""
import datetime
import re


def utc_now():
    return datetime.datetime.now(datetime.UTC).replace(microsecond=0)


def stamp(moment):
    return moment.astimezone(datetime.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def moment(seconds):
    """The time that lies this many seconds after 1970-01-01 UTC."""
    return datetime.datetime.fromtimestamp(seconds, datetime.UTC)


def text(seconds):
    return None if seconds is None else stamp(moment(seconds))


def parse(value):
    """The time of a text, or None. The result has no zone when the text has none."""
    try:
        return datetime.datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def zone(offset):
    """The zone for an offset such as +08:00, or None."""
    parts = re.fullmatch(r"([+-])(\d\d):([0-5]\d)", offset) if isinstance(offset, str) else None
    if not parts or int(parts[2]) > 14:
        return None
    minutes = int(parts[2]) * 60 + int(parts[3])
    return datetime.timezone(datetime.timedelta(minutes=-minutes if parts[1] == "-" else minutes))
