__all__ = [
    "BaseFastSproutError",
    "FastSproutAttributeError",
    "FastSproutError",
    "FastSproutLookupError",
    "FastSproutModuleNotFoundError",
    "FastSproutRuntimeError",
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


class FastSproutModuleNotFoundError(FastSproutError, ModuleNotFoundError):
    """A required optional dependency is unavailable."""


class FastSproutRuntimeError(FastSproutError, RuntimeError):
    """An operation cannot run in the current state."""


class FastSproutValueError(FastSproutError, ValueError):
    """Invalid argument value."""
