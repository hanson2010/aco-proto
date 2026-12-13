"""Refusals are passed on as keys with values, never as finished text."""


class Refused(Exception):
    """A request that ACO does not carry out, with every reason found."""

    def __init__(self, *problems):
        super().__init__(problems)
        self.problems = list(problems)


def problem(key, **values):
    return key, values
