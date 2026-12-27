"""Refusals are passed on as keys with values, never as finished text. Unexpected errors go to the log."""
import sys
import traceback
from datetime import datetime


class Refused(Exception):
    """A request that ACO does not carry out, with every reason found."""

    def __init__(self, *problems):
        super().__init__(problems)
        self.problems = list(problems)


def problem(key, **values):
    return key, values


def log_error(what):
    """The error being handled, with its traceback, on stderr: a service writes that into its log. what: where it happened."""
    sys.stderr.write(f"{datetime.now().astimezone().isoformat(timespec='seconds')} {what}\n{traceback.format_exc()}")
    sys.stderr.flush()
