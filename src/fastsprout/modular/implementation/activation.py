"""Construct a facade using its module settings and native injector."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import (
    AsyncExitStack,
    ExitStack,
    asynccontextmanager,
)
from contextvars import ContextVar
from functools import cached_property
from inspect import getattr_static, isawaitable, iscoroutine
from types import TracebackType
from weakref import ref

from pydantic import AliasChoices, ValidationError
from pydantic_settings import BaseSettings

from fastsprout.actions.action import Action
from fastsprout.actions.action.group_ownership import (
    bind_public_member,
    check_action_members,
)
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.bindings import dependency_bindings
from fastsprout.core.depends.providers import (
    ModuleProvider,
    bind_group_provider,
    bind_unowned_group,
    current_provider,
    provider_scope,
    unbind_group_provider,
)
from fastsprout.core.depends.scope import (
    dependency_resources,
    invocation_scope,
    separate_invocations,
)

from ..protocols import Facadeable, Moduleable
from .facade import (
    Facade,
    bind_function_field,
    prepare_facade_members,
    resolve_facade_fields,
    validate_facade_actions,
)
from .ownership import (
    declared_fields,
    has_native_receiver,
    private_members,
)
from .resources import ModuleResources

__all__ = [
    "ensure_module_inactive",
    "module_scope",
    "open_facade",
    "validate_configuration",
]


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
        names = set(settings.model_fields)
        for name, field in settings.model_fields.items():
            names.add(field.alias or name)
            alias = field.validation_alias
            if alias is not None:
                choices = (
                    alias
                    if isinstance(alias, AliasChoices)
                    else AliasChoices(alias)
                )
                names.update(
                    str(path[0]) for path in choices.convert_to_aliases()
                )
        fields = ", ".join(
            f"{issue['loc'][0] if issue['loc'] and issue['loc'][0] in names else '<model>'}: {issue['type']}"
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


def bind_private_members(
    facade: Facadeable, provider: ModuleProvider, rollback: ExitStack
) -> None:
    for field, group in private_members(facade):
        if (
            isinstance(group, Action)
            and getattr_static(type(facade), field, None) is group
        ):
            continue
        try:
            ref(group)
        except TypeError:
            continue
        if bind_unowned_group(
            group, provider, f"{type(facade).__qualname__}.{field}"
        ):
            rollback.callback(unbind_group_provider, group, provider)


def bind_facade_providers(
    facade: Facadeable, provider: ModuleProvider, rollback: ExitStack
) -> None:
    name = type(facade).__qualname__
    bind_private_members(facade, provider, rollback)
    for field in declared_fields(facade):
        if isinstance(facade, Facade) and isinstance(
            getattr_static(facade, field, None), property | cached_property
        ):
            continue
        group = getattr(facade, field, None)
        bound = bind_public_member(group, provider, f"{name}.{field}")
        if bound is not None:
            rollback.callback(unbind_group_provider, bound, provider)
        bind_function_field(facade, field, group, provider, rollback)
    bind_facade_receiver(facade, provider, name)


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


@asynccontextmanager
async def module_scope(
    settings: BaseSettings | type[BaseSettings] | None,
    configure: Callable[[DependencyInjector], None] | None,
    injector: DependencyInjector,
    resources: AsyncExitStack,
    *,
    suppress_errors: bool,
) -> AsyncIterator[ModuleProvider]:
    validate_configuration(settings, configure)
    settings = load_settings(settings)
    module_resources = ModuleResources(suppress_errors=suppress_errors)
    with (
        provider_scope(injector, module_resources) as provider,
        invocation_scope(isolate=True),
        dependency_bindings(None),
    ):

        def rollback() -> None:
            if not module_resources.ready:
                provider.rollback()

        resources.callback(rollback)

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
            yield provider
        finally:
            dependency_resources.reset(token)
    module_resources.ready = True


async def open_facade[F: Facadeable](
    module: Moduleable[F, BaseSettings],
    injector: DependencyInjector,
    resources: AsyncExitStack,
    *,
    suppress_errors: bool = True,
    on_ready: Callable[[F, ModuleProvider], Awaitable[None]] | None = None,
) -> F:
    settings, configure = module.settings, module.configure
    register_activation(module.facade, resources)
    binding = ExitStack()
    resources.callback(binding.close)
    rollback = ExitStack()
    resources.callback(rollback.close)
    async with module_scope(
        settings,
        configure,
        injector,
        resources,
        suppress_errors=suppress_errors,
    ) as provider:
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
        bind_facade_providers(facade, provider, rollback)
        overrides = injector.dependency_overrides
        declaration = module.facade
        if (previous := overrides.get(declaration)) is None:
            binding.callback(overrides.pop, declaration, None)
        else:
            binding.callback(overrides.__setitem__, declaration, previous)
        overrides[declaration] = lambda: facade
        if on_ready is not None:
            await on_ready(facade, provider)
    rollback.pop_all()
    return facade
