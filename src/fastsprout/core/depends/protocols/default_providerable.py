"""A dependency type can provide its own managed default."""

from collections.abc import AsyncIterator
from typing import Protocol, Self, runtime_checkable

__all__ = ["DefaultProviderable"]


@runtime_checkable
class DefaultProviderable(Protocol):
    @classmethod
    def __fastsprout_default_provider__(cls) -> AsyncIterator[Self]: ...
