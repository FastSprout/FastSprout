__all__ = [
    "BaseFastSproutError",
    "FastSproutAttributeError",
    "FastSproutError",
    "FastSproutLookupError",
    "FastSproutTypeError",
    "FastSproutValueError",
]


class BaseFastSproutError(Exception):
    """Base for all fastsprout exceptions."""


class FastSproutError(BaseFastSproutError):
    """Fastsprout exceptions."""


class FastSproutTypeError(FastSproutError, TypeError):
    """Invalid argument type."""


class FastSproutAttributeError(FastSproutError, AttributeError):
    """Invalid attribute access."""


class FastSproutLookupError(FastSproutError, LookupError):
    """A requested item was not found."""


class FastSproutValueError(FastSproutError, ValueError):
    """Invalid argument value."""
