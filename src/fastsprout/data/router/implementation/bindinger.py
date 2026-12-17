"""Manage resources shared by routed operations in one DataR context."""

from asyncio import Lock
from collections.abc import AsyncIterator, Callable
from contextlib import (
    AbstractAsyncContextManager,
    AsyncExitStack,
    asynccontextmanager,
)
from types import TracebackType
from typing import cast

from fastsprout.data.backend.implementation.bound_signpost import BoundSignpost
from fastsprout.data.backend.protocols import Finalizable
from fastsprout.data.entity import Entitieable, Signpostable
from fastsprout.data.streams.context import StreamContext

__all__ = ["Bindinger", "ResourceManager"]


type ResourceManager = AbstractAsyncContextManager[object]

type ExitFailure = tuple[
    type[BaseException] | None, BaseException | None, TracebackType | None
]


class Bindinger(Finalizable):
    """Per-context signpost registry.

    Every signpost touched in a DataR context is registered once, its
    private factory wrapped so that all binds in the context share ONE opened
    product (e.g. one AsyncSession per signpost). Finalize/abort walk
    registered signposts in priority order and settle the shared
    products through their backends.
    """

    def __init__(
        self,
        backend_flow: Callable[
            [type[Entitieable], Signpostable[ResourceManager]],
            AbstractAsyncContextManager[Finalizable],
        ],
    ) -> None:
        self.backend_flow = backend_flow
        self.signposts: dict[int, Signpostable[ResourceManager]] = {}
        self.backend_flows: dict[
            int, Callable[[], AbstractAsyncContextManager[Finalizable]]
        ] = {}
        self.opened: dict[int, tuple[ResourceManager, object]] = {}
        self.opening: dict[int, ExitFailure] = {}
        self.context: StreamContext = StreamContext()

    def add[E: Entitieable](
        self, entity: type[E]
    ) -> Signpostable[ResourceManager]:
        signpost = cast(Signpostable[ResourceManager], entity.signpost())
        signpost_id = id(signpost)
        if signpost_id not in self.signposts:
            bound = BoundSignpost(
                self.shared_factory(signpost_id, signpost.factory),
                self.context,
                priority=signpost.priority,
            )
            self.signposts[signpost_id] = bound
            self.backend_flows[id(bound)] = lambda: self.backend_flow(
                entity, bound
            )
        return self.signposts[signpost_id]

    def shared_factory(
        self, signpost_id: int, original: Callable[[], ResourceManager]
    ) -> Callable[[], ResourceManager]:
        opening = Lock()

        @asynccontextmanager
        async def shared() -> AsyncIterator[object]:
            async with opening:
                self.context.check()
                if signpost_id not in self.opened:
                    manager = original()
                    self.opening[signpost_id] = (None, None, None)
                    try:
                        product = await manager.__aenter__()
                        if not self.context.active:
                            await manager.__aexit__(*self.opening[signpost_id])
                            self.context.check()
                    finally:
                        del self.opening[signpost_id]
                    self.opened[signpost_id] = (manager, product)
                _, product = self.opened[signpost_id]
            yield product

        return shared

    async def close(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Invalidate streams and release this context's opened products."""
        self.context.close()
        for signpost_id in self.opening:
            self.opening[signpost_id] = (exc_type, exc_value, traceback)
        opened, self.opened = self.opened, {}
        async with AsyncExitStack() as cleanup:
            for manager, _ in reversed(opened.values()):
                cleanup.push_async_callback(
                    manager.__aexit__, exc_type, exc_value, traceback
                )

    def ordered(self) -> list[Signpostable[ResourceManager]]:
        return sorted(
            (
                signpost
                for key, signpost in self.signposts.items()
                if key in self.opened
            ),
            key=lambda signpost: signpost.priority,
            reverse=True,
        )

    async def finalize(self) -> None:
        """Settle the bound backends in descending priority."""
        for signpost in self.ordered():
            async with self.backend_flows[id(signpost)]() as flow:
                await flow.finalize()

    async def abort(self) -> None:
        """Abort the bound backends in ascending priority."""

        async def rollback(signpost: Signpostable[ResourceManager]) -> None:
            async with self.backend_flows[id(signpost)]() as flow:
                await flow.abort()

        async with AsyncExitStack() as cleanup:
            for signpost in self.ordered():
                cleanup.push_async_callback(rollback, signpost)
