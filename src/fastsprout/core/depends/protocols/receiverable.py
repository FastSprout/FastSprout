from typing import Protocol, runtime_checkable

__all__ = ["ReceiverDependencyable"]


@runtime_checkable
class ReceiverDependencyable(Protocol):
    def __depends_receiver__(self) -> bool: ...
