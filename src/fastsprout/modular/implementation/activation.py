"""Construct a facade using its module settings and native injector."""

from asyncio import CancelledError
from collections.abc import Callable
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    AsyncExitStack,
    ExitStack,
)
from contextvars import ContextVar
from inspect import isawaitable, iscoroutine
from types import TracebackType

from pydantic import ValidationError
from pydantic_settings import BaseSettings

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.bindings import dependency_bindings
from fastsprout.core.depends.providers import (
    ModuleProvider,
    bind_group_provider,
    current_provider,
    provider_scope,
    unbind_group_provider,
)
from fastsprout.core.depends.scope import (
    InvocationResources,
    dependency_resources,
    invocation_scope,
    separate_invocations,
)

from ..protocols import Facadeable, Moduleable
from .facade import (
    Facade,
    prepare_facade_members,
    resolve_facade_fields,
    validate_facade_actions,
)
from .ownership import (
    bind_public_member,
    check_action_members,
    declared_fields,
    has_native_receiver,
)

__all__ = ["ensure_module_inactive", "open_facade", "validate_configuration"]


active_modules: ContextVar[tuple[list[type[Facadeable]], ...]] = ContextVar(
    "fastsprout_active_modules", default=()
)


def ensure_module_inactive(facade: type[Facadeable]) -> None:
    if any(entry and entry[0] is facade for entry in active_modules.get()):
        raise FastSproutError(
            f"Module {facade.__qualname__} is already active in this context"
        )


def register_activation(
    facade: type[Facadeable], resources: AsyncExitStack
) -> None:
    ensure_module_inactive(facade)
    active = tuple(entry for entry in active_modules.get() if entry)
    entry: list[type[Facadeable]] = [facade]
    active_modules.set((*active, entry))
    resources.callback(entry.clear)


class ModuleResources(InvocationResources):
    ready = False
    closed = False

    def __init__(self, *, suppress_errors: bool) -> None:
        super().__init__()
        self.suppress_errors = suppress_errors

    def can_suppress(self, error: BaseException | None) -> bool:
        return (
            self.ready
            and self.suppress_errors
            and not isinstance(error, CancelledError)
            and not (
                isinstance(error, BaseExceptionGroup)
                and error.subgroup(CancelledError) is not None
            )
        )

    def check_open(self) -> None:
        if self.closed:
            raise FastSproutError(
                "Cannot acquire a resource after its module has closed"
            )

    async def enter_async_context[T](
        self, cm: AbstractAsyncContextManager[T]
    ) -> T:
        self.check_open()
        stack = AsyncExitStack()
        value = await stack.enter_async_context(cm)
        try:
            self.check_open()
        except FastSproutError as error:
            await stack.__aexit__(type(error), error, error.__traceback__)
            raise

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
        self.check_open()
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


def validate_configuration(settings: object, configure: object) -> None:
    if configure is not None and not callable(configure):
        raise FastSproutError(
            "Module configure must be callable, "
            f"got {type(configure).__qualname__}"
        )
    if settings is not None and not (
        isinstance(settings, BaseSettings)
        or (isinstance(settings, type) and issubclass(settings, BaseSettings))
    ):
        raise FastSproutError(
            "Module settings must be BaseSettings, "
            f"got {type(settings).__qualname__}"
        )


def register_settings(
    settings: BaseSettings | None, injector: DependencyInjector
) -> None:
    if settings is None:
        return
    injector.dependency_providers.update(
        {
            settings_type: lambda: settings
            for settings_type in type(settings).__mro__
            if issubclass(settings_type, BaseSettings)
        }
    )


def load_settings[S: BaseSettings](settings: S | type[S] | None) -> S | None:
    if not isinstance(settings, type):
        return settings
    try:
        return settings()
    except ValidationError as error:
        fields = ", ".join(
            f"{'.'.join(map(str, issue['loc'])) or '<model>'}: {issue['type']}"
            for issue in error.errors(include_input=False, include_url=False)
        )
        raise FastSproutError(
            f"Invalid settings for {settings.__qualname__}: {fields}"
        ) from None


def bind_facade_receiver(
    facade: Facadeable, provider: ModuleProvider, name: str
) -> None:
    if not isinstance(facade, Facade) and not has_native_receiver(facade):
        return
    if bind_public_member(facade, provider, name) is None:
        check_action_members(facade, provider, name)
        bind_group_provider(facade, provider, name)


def bind_facade_providers(facade: Facadeable, provider: ModuleProvider) -> None:
    name = type(facade).__qualname__
    with ExitStack() as rollback:
        for field in declared_fields(facade):
            group = getattr(facade, field, None)
            bound = bind_public_member(group, provider, f"{name}.{field}")
            if bound is not None:
                rollback.callback(unbind_group_provider, bound, provider)
        bind_facade_receiver(facade, provider, name)
        rollback.pop_all()


def configure_module(
    configure: Callable[[DependencyInjector], object],
    injector: DependencyInjector,
) -> None:
    result = configure(injector)
    if isawaitable(result):
        if iscoroutine(result):
            result.close()
        raise FastSproutError(
            "Module configure must complete synchronously, "
            f"got {type(result).__qualname__}"
        )


async def open_facade[F: Facadeable, S: BaseSettings](
    module: Moduleable[F, S],
    injector: DependencyInjector,
    resources: AsyncExitStack,
    *,
    suppress_errors: bool = True,
) -> F:
    settings, configure = module.settings, module.configure
    validate_configuration(settings, configure)
    register_activation(module.facade, resources)
    settings = load_settings(settings)
    module_resources = ModuleResources(suppress_errors=suppress_errors)
    binding = ExitStack()
    resources.callback(binding.close)
    with (
        provider_scope(injector, module_resources) as provider,
        invocation_scope(isolate=True),
        dependency_bindings(None),
    ):

        async def close(
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            traceback: TracebackType | None,
        ) -> bool | None:
            provider_token = current_provider.set(provider)
            try:
                with separate_invocations(), dependency_bindings(None):
                    provider.close_streams_on_exit(module_resources, exc)
                    suppressed = await module_resources.__aexit__(
                        exc_type, exc, traceback
                    )
                    return suppressed and module_resources.can_suppress(exc)
            finally:
                module_resources.closed = True
                current_provider.reset(provider_token)

        resources.push_async_exit(close)
        token = dependency_resources.set(module_resources)
        try:
            register_settings(settings, injector)
            if configure is not None:
                configure_module(configure, injector)
            facade = await injector.aresolve(
                DependsClass(module.facade), module.facade
            )
            if not isinstance(facade, module.facade):
                raise FastSproutError(
                    f"Module provider for {module.facade.__qualname__} "
                    f"returned {type(facade).__qualname__}"
                )
            prepare_facade_members(type(facade))
            validate_facade_actions(type(facade))
            await resolve_facade_fields(facade, injector)
            bind_facade_providers(facade, provider)
        finally:
            dependency_resources.reset(token)
    overrides = injector.dependency_overrides
    declaration = module.facade
    if (previous := overrides.get(declaration)) is None:
        binding.callback(overrides.pop, declaration, None)
    else:
        binding.callback(overrides.__setitem__, declaration, previous)
    overrides[declaration] = lambda: facade
    module_resources.ready = True
    return facade
