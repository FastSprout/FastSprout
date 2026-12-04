"""Construct a facade using its module settings and native injector."""

from asyncio import CancelledError
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    AsyncExitStack,
    ExitStack,
)
from contextvars import ContextVar
from types import TracebackType

from pydantic_settings import BaseSettings

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.bindings import dependency_bindings
from fastsprout.core.depends.providers import current_provider, provider_scope
from fastsprout.core.depends.scope import (
    dependency_resources,
    invocation_scope,
    separate_invocations,
)

from ..protocols import Facadeable, Moduleable

__all__ = ["open_facade"]


active_modules: ContextVar[tuple[list[type[Facadeable]], ...]] = ContextVar(
    "fastsprout_active_modules", default=()
)


def register_activation(
    facade: type[Facadeable], resources: AsyncExitStack
) -> None:
    active = tuple(entry for entry in active_modules.get() if entry)
    if any(entry[0] is facade for entry in active):
        raise FastSproutError(
            f"Module {facade.__qualname__} is already active in this context"
        )
    entry: list[type[Facadeable]] = [facade]
    active_modules.set((*active, entry))
    resources.callback(entry.clear)


class ModuleResources(AsyncExitStack):
    ready = False

    def __init__(self, *, suppress_errors: bool) -> None:
        super().__init__()
        self.suppress_errors = suppress_errors

    def can_suppress(self, error: BaseException | None) -> bool:
        return (
            self.ready
            and self.suppress_errors
            and not isinstance(error, CancelledError)
        )

    async def enter_async_context[T](
        self, cm: AbstractAsyncContextManager[T]
    ) -> T:
        stack = AsyncExitStack()
        value = await stack.enter_async_context(cm)

        async def close(
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            traceback: TracebackType | None,
        ) -> bool | None:
            suppressed = await stack.__aexit__(exc_type, exc, traceback)
            return suppressed and self.can_suppress(exc)

        self.push_async_exit(close)
        return value

    def enter_context[T](self, cm: AbstractContextManager[T]) -> T:
        stack = ExitStack()
        value = stack.enter_context(cm)

        def close(
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            traceback: TracebackType | None,
        ) -> bool | None:
            suppressed = stack.__exit__(exc_type, exc, traceback)
            return suppressed and self.can_suppress(exc)

        self.push(close)
        return value


async def open_facade[F: Facadeable, S: BaseSettings](
    module: Moduleable[F, S],
    injector: DependencyInjector,
    resources: AsyncExitStack,
    *,
    suppress_errors: bool = True,
) -> F:
    register_activation(module.facade, resources)
    module_resources = ModuleResources(suppress_errors=suppress_errors)
    with (
        provider_scope(injector, module_resources) as provider,
        invocation_scope(isolate=True),
    ):

        async def close(
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            traceback: TracebackType | None,
        ) -> bool | None:
            provider_token = current_provider.set(provider)
            try:
                with separate_invocations(), dependency_bindings(None):
                    suppressed = await module_resources.__aexit__(
                        exc_type, exc, traceback
                    )
                    return suppressed and module_resources.can_suppress(exc)
            finally:
                current_provider.reset(provider_token)

        resources.push_async_exit(close)
        token = dependency_resources.set(module_resources)
        try:
            settings = module.settings
            if settings is not None:
                injector.dependency_providers[type(settings)] = lambda: settings
            if module.configure is not None:
                module.configure(injector)
            facade = await injector.aresolve(
                DependsClass(module.facade), module.facade
            )
        finally:
            dependency_resources.reset(token)
    if not isinstance(facade, module.facade):
        raise FastSproutError(
            f"Module provider for {module.facade.__qualname__} "
            f"returned {type(facade).__qualname__}"
        )
    module_resources.ready = True
    return facade
