"""Closed scopes release dependencies even if their context was copied."""

from contextlib import AsyncExitStack
from contextvars import copy_context
from weakref import ref

import pytest

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends.providers import current_provider, provider_scope
from fastsprout.core.depends.scope import (
    current_dependency_cache,
    invocation_scope,
)


async def test_closed_module_scope_releases_its_injector() -> None:
    injector = DependencyInjector()
    injector_ref = ref(injector)

    async with AsyncExitStack() as resources:
        with provider_scope(injector, resources):
            inherited = copy_context()
        del injector
        provider = inherited.get(current_provider)
        assert provider is not None
        assert provider() is injector_ref()

    assert injector_ref() is None
    with pytest.raises(FastSproutError, match="Module activation is closed"):
        provider()


def test_closed_context_releases_cached_dependencies() -> None:
    class Dependency:
        pass

    with invocation_scope():
        value = Dependency()
        reference = ref(value)
        cache = current_dependency_cache()
        assert cache is not None
        cache[Dependency] = value
        inherited = copy_context()
        del value

    assert inherited.run(current_dependency_cache) is None
    assert not cache
    assert reference() is None
