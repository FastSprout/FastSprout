"""Construct a facade using its module settings and native injector."""

from contextlib import AsyncExitStack

from pydantic_settings import BaseSettings

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.providers import provider_scope
from fastsprout.core.depends.scope import dependency_resources, invocation_scope

from ..protocols import Facadeable, Moduleable

__all__ = ["open_facade"]


async def open_facade[F: Facadeable, S: BaseSettings](
    module: Moduleable[F, S],
    injector: DependencyInjector,
    resources: AsyncExitStack,
) -> F:
    with provider_scope(injector, resources), invocation_scope(isolate=True):
        token = dependency_resources.set(resources)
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
    return facade
