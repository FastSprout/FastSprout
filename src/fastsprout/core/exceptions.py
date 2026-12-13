__all__ = [
    "BaseFastSproutError",
    "FastSproutAttributeError",
    "FastSproutError",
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


class FastSproutValueError(FastSproutError, ValueError):
    """Invalid argument value."""
