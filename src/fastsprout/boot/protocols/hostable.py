"""The capabilities available during a host's lifetime."""

from typing import Protocol

from fastsprout.modular import Facadeable

__all__ = ["Hostable"]


class Hostable(Protocol):
    """Expose facades during one asynchronous host lifetime."""

    @property
    def active(self) -> bool: ...

    def get[F: Facadeable](self, facade: type[F]) -> F:
        """Return the active facade; raise FastSproutError outside its lifetime."""
        ...  # pragma: no cover
