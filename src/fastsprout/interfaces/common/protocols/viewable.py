"""Adapters that request public facade instances for a view."""

from typing import Protocol, runtime_checkable

__all__ = ["ViewAdapterable"]


@runtime_checkable
class ViewAdapterable(Protocol):
    @property
    def view(self) -> type | None: ...
