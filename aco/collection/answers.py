"""What can be wrong with the answer of a controller."""


class BadAnswer(Exception):
    """The answer does not follow the protocol."""


class NoValue(Exception):
    """The controller answers that it has no such value."""
