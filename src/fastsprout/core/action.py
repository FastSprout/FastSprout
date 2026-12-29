from __future__ import annotations

from collections.abc import AsyncIterator, Coroutine, Iterable, Sequence
from pathlib import Path
from types import CodeType
from typing import (
    ClassVar,
    Concatenate,
    Never,
    Protocol,
    overload,
    runtime_checkable,
)

from fastsprout.core.types.schema import Schema

__all__ = [
    "ActionGroupable",
    "ActionPayload",
    "ActionResult",
    "ActionReturn",
    "ActionTarget",
    "Actionable",
    "CallableActionable",
    "DeclaredActionable",
    "FunctionActionable",
    "IterableActionable",
    "IterableTriggerActionable",
    "IteratorActionable",
    "IteratorTriggerActionable",
    "MethodActionable",
    "NullableActionable",
    "SequenceActionable",
    "SequenceTriggerActionable",
    "StaticActionOwnable",
    "TriggerActionable",
]


class CallableActionable[**P, R](Protocol):
    """An action with its native Python signature and return type."""

    def __call__(self, /, *args: P.args, **kwargs: P.kwargs) -> R: ...


class FunctionActionable[**P, R](CallableActionable[P, R], Protocol):
    @property
    def __code__(self) -> CodeType: ...


class MethodActionable[Owner, **P, R](Protocol):
    @property
    def __code__(self) -> CodeType: ...

    @classmethod
    def __call__(cls, self: Owner, *args: P.args, **kwargs: P.kwargs) -> R: ...


class StaticActionOwnable(Protocol):
    __fastsprout_static_actions__: ClassVar[bool]


class DeclaredActionable[**P, R](CallableActionable[P, R], Protocol):
    """Keep the signature of a decorated function in a facade or service."""

    @overload
    def __get__(
        self,
        instance: StaticActionOwnable | None,
        owner: type[StaticActionOwnable],
        /,
    ) -> CallableActionable[P, R]: ...

    @overload
    def __get__[Owner, **Q, V](
        self: DeclaredActionable[Concatenate[type[Owner], Q], V],
        instance: Owner | type[Owner] | None,
        owner: type[Owner],
        /,
    ) -> CallableActionable[Q, V]: ...

    @overload
    def __get__[Owner, **Q, V](
        self: DeclaredActionable[Concatenate[Owner, Q], V],
        instance: Owner,
        owner: type[Owner],
        /,
    ) -> CallableActionable[Q, V]: ...

    @overload
    def __get__(
        self, instance: object, owner: type[object], /
    ) -> CallableActionable[P, R]: ...


type ActionPayload = Schema | Path
type ActionResult = ActionPayload | Iterable[Schema] | None
type ActionReturn = (
    Coroutine[object, object, ActionResult]
    | AsyncIterator[Schema]
    | ActionResult
)
type ActionTarget[I: ActionPayload] = (
    Actionable[I, ActionPayload]
    | NullableActionable[I, ActionPayload | None]
    | IterableActionable[I, Schema]
    | IteratorActionable[I, Schema]
    | TriggerActionable[ActionPayload]
    | IterableTriggerActionable[Schema]
    | IteratorTriggerActionable[Schema]
    | CallableActionable[[], Coroutine[object, object, ActionResult]]
    | MethodActionable[Never, [I], ActionReturn]
    | MethodActionable[Never, [], ActionReturn]
    | classmethod[Never, [I], ActionReturn]
    | classmethod[Never, [], ActionReturn]
    | staticmethod[[I], ActionReturn]
    | staticmethod[[], ActionReturn]
)


@runtime_checkable
class Actionable[I: ActionPayload, O: ActionPayload](Protocol):
    """Atomic unit of work in fastsprout.

    Actions take a single typed payload and return a typed result.
    Exposed through channels (REST, CLI, task, event) via decorators
    from interface layers.
    """

    async def __call__(self, payload: I, /) -> O: ...


@runtime_checkable
class NullableActionable[I: ActionPayload, O: ActionPayload | None](Protocol):
    """Atomic unit of work in fastsprout.

    Actions take a single typed payload and return a typed result or nullable value.
    Exposed through channels (REST, CLI, task, event) via decorators
    from interface layers.
    """

    async def __call__(self, payload: I, /) -> O | None: ...


@runtime_checkable
class IterableActionable[I: ActionPayload, O: Schema](Protocol):
    """Atomic unit of work in fastsprout.

    Actions take a single typed payload and return a typed result.
    Exposed through channels (REST, CLI, task, event) via decorators
    from interface layers.
    """

    async def __call__(self, payload: I, /) -> Iterable[O]: ...


@runtime_checkable
class IteratorActionable[I: ActionPayload, O: Schema](Protocol):
    """Atomic unit of work in fastsprout.

    Actions take a single typed payload and return a typed result.
    Exposed through channels (REST, CLI, task, event) via decorators
    from interface layers.
    """

    def __call__(self, payload: I, /) -> AsyncIterator[O]: ...


@runtime_checkable
class SequenceActionable[I: ActionPayload, O: Schema](Protocol):
    """Atomic unit of work in fastsprout.

    Actions take a single typed payload and return a typed result.
    Exposed through channels (REST, CLI, task, event) via decorators
    from interface layers.
    """

    async def __call__(self, payload: I, /) -> Sequence[O]: ...


@runtime_checkable
class TriggerActionable[O: ActionPayload](Protocol):
    """Action triggered without payload (cron jobs, no-input commands)."""

    async def __call__(self, /) -> O: ...


@runtime_checkable
class IterableTriggerActionable[O: Schema](Protocol):
    """Action triggered without payload (cron jobs, no-input commands)."""

    async def __call__(self, /) -> Iterable[O]: ...


@runtime_checkable
class IteratorTriggerActionable[O: Schema](Protocol):
    """Action triggered without payload (cron jobs, no-input commands)."""

    def __call__(self, /) -> AsyncIterator[O]: ...


@runtime_checkable
class SequenceTriggerActionable[O: Schema](Protocol):
    """Action triggered without payload (cron jobs, no-input commands)."""

    async def __call__(self, /) -> Sequence[O]: ...


@runtime_checkable
class ActionGroupable(Protocol):
    """Contract for a class that groups multiple decorated actions."""

    __action_group__: ClassVar[bool]
