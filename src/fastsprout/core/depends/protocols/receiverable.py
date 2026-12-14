from typing import Protocol, runtime_checkable

__all__ = ["BoundReceiverable", "ReceiverDependencyable"]


class BoundReceiverable(Protocol):
    @property
    def bound_owner(self) -> object | None: ...


@runtime_checkable
class ReceiverDependencyable(Protocol):
    def __depends_receiver__(self) -> bool: ...
