"""Closed scopes release dependencies even if their context was copied."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import AsyncExitStack
from contextvars import copy_context
from sys import getswitchinterval, setswitchinterval
from threading import Barrier, Event, Thread
from time import sleep
from weakref import ref

import pytest

import fastsprout.core.depends.providers as providers
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends.providers import (
    ModuleProvider,
    bind_group_provider,
    current_provider,
    group_provider,
    has_group_provider,
    provider_scope,
    use_group_provider,
)
from fastsprout.core.depends.scope import (
    async_invocation_scope,
    current_dependency_cache,
    dependency_resources,
    invocation_scope,
    separate_cache,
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


async def test_separate_cache_retains_resources_and_restores_after_failure() -> (
    None
):
    # given
    async with async_invocation_scope() as parent:
        parent["value"] = "parent"
        resources = dependency_resources.get()
        assert resources is not None

        # when
        with pytest.raises(ValueError, match="failed"):
            with separate_cache():
                assert current_dependency_cache() is None
                assert dependency_resources.get() is resources
                with invocation_scope() as child:
                    child["value"] = "child"
                raise ValueError("failed")

        # then
        assert current_dependency_cache() is parent
        assert parent["value"] == "parent"
        assert dependency_resources.get() is resources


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


async def test_copied_context_does_not_keep_group_alive() -> None:
    # given
    class Group:
        pass

    injector = DependencyInjector()
    group = Group()
    reference = ref(group)

    async with AsyncExitStack() as resources:
        with provider_scope(injector, resources) as provider:
            bind_group_provider(group, provider, "group")
            with use_group_provider(group):
                inherited = copy_context()

            # when
            del group

            # then
            assert reference() is None
            assert inherited.get(current_provider) is provider


def test_rollback_allows_concurrent_group_collection() -> None:
    # given
    class Group:
        pass

    provider = ModuleProvider(DependencyInjector())
    other_provider = ModuleProvider(DependencyInjector())
    retained = Group()
    other = Group()
    bind_group_provider(retained, provider, "retained")
    bind_group_provider(other, other_provider, "other")
    groups = [Group() for _ in range(30_000)]
    for group in groups:
        bind_group_provider(group, provider, "group")
    ready = Event()

    def release() -> None:
        ready.wait()
        groups.clear()

    worker = Thread(target=release)
    interval = getswitchinterval()
    setswitchinterval(0.000001)
    worker.start()
    try:
        # when
        ready.set()
        provider.rollback()
    finally:
        worker.join()
        setswitchinterval(interval)

    # then
    assert not groups
    assert not has_group_provider(retained)
    assert has_group_provider(other)


def test_concurrent_rollbacks_are_idempotent() -> None:
    # given
    class Group:
        pass

    provider = ModuleProvider(DependencyInjector())
    groups = [Group() for _ in range(15_000)]
    for group in groups:
        bind_group_provider(group, provider, "group")
    barrier = Barrier(2)

    def rollback() -> None:
        barrier.wait(timeout=5)
        provider.rollback()

    # when
    interval = getswitchinterval()
    setswitchinterval(0.000001)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            calls = [executor.submit(rollback) for _ in range(2)]
            for call in calls:
                call.result()
    finally:
        setswitchinterval(interval)

    # then
    assert not has_group_provider(groups[0])


def test_concurrent_modules_cannot_both_claim_a_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    class Group:
        pass

    group = Group()
    owners = (
        ModuleProvider(DependencyInjector()),
        ModuleProvider(DependencyInjector()),
    )
    barrier = Barrier(2)
    check = providers.check_group_owner

    def slow_check(
        target: object, owner: Callable[[], DependencyInjector], field: str
    ) -> None:
        check(target, owner, field)
        sleep(0.02)

    monkeypatch.setattr(providers, "check_group_owner", slow_check)

    def claim(owner: ModuleProvider) -> bool:
        barrier.wait(timeout=5)
        try:
            bind_group_provider(group, owner, "group")
        except FastSproutError:
            return False
        return True

    # when
    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(claim, owners))

    # then
    assert sorted(outcomes) == [False, True]


def test_rollback_cannot_remove_a_new_owner() -> None:
    # given
    class Group:
        pass

    group = Group()
    first, second = (
        ModuleProvider(DependencyInjector()),
        ModuleProvider(DependencyInjector()),
    )
    bind_group_provider(group, first, "group")
    paused, resume, finished = Event(), Event(), Event()
    calls = 0

    class PausedReference(ref[ModuleProvider]):
        def __call__(self) -> ModuleProvider | None:
            nonlocal calls
            calls += 1
            if calls == 2:
                paused.set()
                if not resume.wait(5):
                    raise FastSproutError("Rollback was not resumed")
            return super().__call__()

    reference, _ = providers.group_providers[id(group)]
    providers.group_providers[id(group)] = (reference, PausedReference(first))

    def rebind() -> None:
        first.rollback()
        bind_group_provider(group, second, "group")
        finished.set()

    # when
    with ThreadPoolExecutor(max_workers=2) as executor:
        old = executor.submit(first.rollback)
        try:
            assert paused.wait(5)
            new = executor.submit(rebind)
            assert not finished.wait(0.1)
        finally:
            resume.set()
        old.result(timeout=5)
        new.result(timeout=5)

    # then
    assert group_provider(group) is second
