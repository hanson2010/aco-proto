"""What can be wrong with the answer of a controller, or with one value in it."""


class BadAnswer(Exception):
    """The answer does not follow the protocol."""


class Denied(BadAnswer):
    """The login was refused."""


class Stated(float):
    """A value that the controller itself calls bad or uncertain."""

    def __new__(cls, value, quality):
        found = super().__new__(cls, value)
        found.quality = quality
        return found


class NoValue(Exception):
    """The controller answers that it has no such value."""
