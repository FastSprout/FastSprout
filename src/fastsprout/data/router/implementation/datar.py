from collections.abc import AsyncIterator, Sequence
from contextlib import AbstractAsyncContextManager
from types import TracebackType
from typing import Self, cast, overload

from fastsprout.core.depends import DependsClass
from fastsprout.core.event import EventPublishable
from fastsprout.data.backend.protocols import (
    Backendable,
    DataAbilitable,
    Finalizable,
)
from fastsprout.data.capabilities import BaseQuery
from fastsprout.data.capabilities.query import JoinedQueryable
from fastsprout.data.entity import Entitieable, Signpostable
from fastsprout.data.router.exceptions import DataRError, NoBackendError
from fastsprout.data.router.protocols import Routerable
from fastsprout.data.streams.implementation import JoinedStream
from fastsprout.data.streams.protocols import (
    AsyncEntityStreamable,
    AsyncJoinedStreamable,
)

from .bindinger import Bindinger, ResourceManager
from .dependencies import AbilityDependencies, guard_ability
from .routed_join import RoutedJoin

error: ModuleNotFoundError
try:
    # The router supports non-SQL backends without SQL dependencies.
    # pylint: disable-next=local-import
    from fastsprout.data.backend.sql import SQLEntity

    # pylint: disable-next=local-import
    from fastsprout.data.backend.sql.capabilities import SQLAbilitable

    # pylint: disable-next=local-import
    from fastsprout.data.backend.sql.data_backend import SQLDataBackend
except ModuleNotFoundError as error:
    if error.name not in {"sqlalchemy", "sqlmodel"}:
        raise
    SQL_SUPPORT = None
else:
    SQL_SUPPORT = (SQLEntity, SQLDataBackend, SQLAbilitable)

__all__ = ["DataR"]


def backend_of[E: Entitieable](
    entity: type[E],
) -> type[Backendable[ResourceManager, Finalizable]]:
    match entity:
        case entity if SQL_SUPPORT is not None and issubclass(
            entity, SQL_SUPPORT[0]
        ):
            return SQL_SUPPORT[1]
        case _:
            raise NoBackendError(f"Not found backend for entity: {entity}")


def ability_of[E: Entitieable](
    entity: type[E],
) -> type[
    DataAbilitable[E, ResourceManager, BaseQuery[E, object], Finalizable]
]:
    match entity:
        case entity if SQL_SUPPORT is not None and issubclass(
            entity, SQL_SUPPORT[0]
        ):
            return cast(
                type[
                    DataAbilitable[
                        E, ResourceManager, BaseQuery[E, object], Finalizable
                    ]
                ],
                SQL_SUPPORT[2],
            )
        case _:
            raise NoBackendError(f"Not found backend for entity: {entity}")


class DataR(Routerable):
    dependencies: Sequence[DependsClass] = ()

    @classmethod
    async def __fastsprout_default_provider__(cls) -> AsyncIterator[Self]:
        async with cls() as datar:
            yield datar

    def __init__(
        self,
        *,
        bus: EventPublishable | None = None,
        dependencies: Sequence[DependsClass] | None = None,
    ) -> None:
        self.bindings: Bindinger | None = None
        self.closing: bool = False
        self.bus: EventPublishable | None = bus
        if dependencies is not None:
            self.dependencies = dependencies

    async def __aenter__(self) -> Self:
        if self.bindings is not None or self.closing:
            raise DataRError("This DataR context is already active or closing")
        self.bindings = Bindinger(
            lambda entity, signpost: backend_of(entity)(signpost).bind()
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        bindings, self.bindings = self.bindings, None
        if bindings is None:
            return
        self.closing = True
        try:
            if exc_type is None:
                await bindings.finalize()
            else:
                await bindings.abort()
        except BaseException as error:
            await bindings.close(type(error), error, error.__traceback__)
            raise
        else:
            await bindings.close(exc_type, exc_value, traceback)
        finally:
            self.closing = False

    @property
    def __init_bindings__(self) -> Bindinger:
        if self.bindings is None:
            raise DataRError("DataR is not initialized!")
        return self.bindings

    def ability[E: Entitieable](
        self, entity: type[E]
    ) -> DataAbilitable[E, ResourceManager, BaseQuery[E, object], Finalizable]:
        signpost = self.__init_bindings__.add(entity)
        ability = ability_of(entity)(signpost, bus=self.bus)
        ability.entity = entity
        if self.dependencies:
            guard_ability(ability, signpost, self, self.dependencies, self.bus)
        return ability

    @overload
    def stream[E: Entitieable, ContextT, *Ts](
        self, q: JoinedQueryable[E, ContextT, *Ts]
    ) -> AsyncJoinedStreamable[*Ts]: ...

    @overload
    def stream[E: Entitieable, StatementT](
        self, q: BaseQuery[E, StatementT]
    ) -> AsyncEntityStreamable[E]: ...

    def stream[E: Entitieable, StatementT, ContextT, *Ts](
        self, q: BaseQuery[E, StatementT] | JoinedQueryable[E, ContextT, *Ts]
    ) -> AsyncEntityStreamable[E] | AsyncJoinedStreamable[*Ts]:
        if isinstance(q, JoinedQueryable):
            signpost = cast(
                Signpostable[AbstractAsyncContextManager[ContextT]],
                self.__init_bindings__.add(q.entity),
            )
            if self.dependencies:

                async def read(
                    query: JoinedQueryable[E, ContextT, *Ts],
                ) -> None:
                    """Provide the joined read's arguments to dependencies."""

                signpost = AbilityDependencies(self, self.dependencies).stream(
                    signpost, read, q
                )
            return q.stream(signpost)
        if isinstance(q, BaseQuery):
            self.__init_bindings__.add(q.entity)
            ability = self.ability(q.entity)
            return ability.stream(q)
        raise DataRError(f"Not supported source: {q}")

    def join[E: Entitieable, StatementT](
        self, q: BaseQuery[E, StatementT]
    ) -> RoutedJoin[E]:
        """Start a lazy inner join; consume it inside this DataR context."""
        return RoutedJoin(self, JoinedStream(self.stream(q)))

    async def finalize(self) -> None:
        """Flush staged intents, then finalize backends in descending priority."""
        await self.__init_bindings__.finalize()

    async def abort(self) -> None:
        """Drop staged intents and abort bound backends."""
        bindings = self.__init_bindings__
        try:
            await bindings.abort()
        except BaseException as error:
            if self.bindings is bindings:
                self.bindings = None
                self.closing = True
                try:
                    await bindings.close(
                        type(error), error, error.__traceback__
                    )
                finally:
                    self.closing = False
            raise
