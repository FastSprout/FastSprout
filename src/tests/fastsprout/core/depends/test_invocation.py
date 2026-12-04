import asyncio
from weakref import ReferenceType, ref

import pytest

from fastsprout.actions import action
from fastsprout.core import (
    Chunk,
    DependencyInjector,
    Depends,
    FastSproutError,
    dataclass,
    inject_depends,
)
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.invocation import with_dependencies
from fastsprout.core.depends.scope import current_dependency_cache
from fastsprout.core.types.iterable import resolve_any_iterable
from fastsprout.testing.core import given, then, when


@dataclass
class UnhashableProvider:
    value: int

    def __call__(self) -> int:
        return self.value


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_unhashable_provider_resolution(asynchronous: bool) -> None:
    # given
    provider = UnhashableProvider(42)
    injector = DependencyInjector()

    # when
    result = (
        await injector.aresolve(Depends(provider), int)
        if asynchronous
        else injector.resolve(Depends(provider), int)
    )

    # then
    assert result == 42


async def test_unhashable_provider_in_action() -> None:
    # given
    provider = UnhashableProvider(42)

    @action
    async def read(value: int = Depends(provider)) -> int:
        return value

    # when
    result = await read()

    # then
    assert result == 42


async def test_unhashable_provider_in_action_dependencies() -> None:
    # given
    provider = UnhashableProvider(42)

    @action(dependencies=[Depends(provider)])
    async def read() -> int:
        return 42

    # when
    result = await read()

    # then
    assert result == 42


async def test_provider_hash_method_can_raise_type_error() -> None:
    class Provider:
        def __hash__(self) -> int:
            raise TypeError("Cannot hash this provider")

        def __call__(self) -> int:
            return 42

    provider = Provider()

    @action
    async def read(value: int = Depends(provider)) -> int:
        return value

    assert await read() == 42


@pytest.mark.parametrize("override", [False, True])
async def test_unhashable_registered_provider_uses_own_settings(
    override: bool,
) -> None:
    @dataclass
    class Settings:
        value: int

    @dataclass
    class Provider:
        async def __call__(self, settings: Settings = Depends()) -> int:
            return settings.value

    def contract() -> int:
        raise AssertionError("The configured provider must be used")

    def injector(value: int) -> DependencyInjector:
        result = DependencyInjector()
        result.dependency_providers[Settings] = lambda: Settings(value)
        providers = (
            result.dependency_overrides
            if override
            else result.dependency_providers
        )
        providers[contract] = Provider()
        return result

    first, second = injector(7), injector(11)
    values = await asyncio.gather(
        first.aresolve(Depends(contract), int),
        second.aresolve(Depends(contract), int),
    )
    assert values == [7, 11]


@pytest.mark.parametrize("same_provider", [False, True])
@pytest.mark.parametrize("use_cache", [False, True])
async def test_unhashable_provider_cache(
    same_provider: bool, use_cache: bool
) -> None:
    # given
    @dataclass
    class Provider:
        value: int

        def __call__(self) -> int:
            calls.append(self)
            return self.value

    calls: list[Provider] = []
    first = Provider(7)
    second = first if same_provider else Provider(7)

    @action
    async def read(
        left: int = Depends(first, use_cache=use_cache),
        right: int = Depends(second, use_cache=use_cache),
    ) -> int:
        return left + right

    # when
    result = await read()

    # then
    assert result == 14
    assert calls[0] is first
    assert len(calls) == (1 if same_provider and use_cache else 2)
    if len(calls) == 2:
        assert calls[1] is second


class TestInvocationDependencies:
    calls: list[str]
    values: list[ReferenceType[memoryview]]
    failure: type[BaseException] | None

    def source(self) -> int:
        self.calls.append("source")
        return 7

    def transient(self) -> memoryview:
        value = memoryview(b"dependency result")
        self.values.append(ref(value))
        return value

    async def execute(self, operation: str) -> None:
        self.calls.append(operation)
        if operation == "abort" and self.failure is not None:
            raise self.failure

    @pytest.mark.parametrize("use_cache", [True, False])
    @pytest.mark.parametrize(
        "failure", [None, ValueError, asyncio.CancelledError]
    )
    @inject_depends
    async def test_nested_providers_without_operation_arguments_share_cache(
        self, use_cache: bool, failure: type[BaseException] | None
    ) -> None:
        # given
        self.calls = []
        self.values = []
        self.failure = failure

        def nested(value: int = Depends(self.source)) -> int:
            self.calls.append("nested")
            return value

        def check(operation: str, value: int = Depends(nested)) -> None:
            assert value == 7

        guarded = with_dependencies(
            self.execute,
            [Depends(check), Depends(self.transient, use_cache=use_cache)],
        )

        # when
        await guarded("create")
        await guarded("delete")

        # then
        assert self.calls == ["source", "nested", "create", "delete"]
        cache = current_dependency_cache()
        assert cache is not None
        shared_size = len(cache)

        # when
        for _ in range(20):
            await guarded("update")
        if failure is not None:
            # then
            with pytest.raises(failure):
                await guarded("abort")

        # then
        assert all(value() is None for value in self.values)
        assert len(cache) == shared_size
        assert self.calls.count("source") == self.calls.count("nested") == 1


class TestChunkReplacement:
    @given("a dependency returning a replacement chunk")
    def replacement(self) -> DependsClass:
        def replace() -> Chunk[int]:
            return Chunk(resolve_any_iterable([7]))

        return Depends(replace)

    @when("an operation without exactly one chunk receives a replacement")
    async def rejected(
        self, replacement: DependsClass, two_chunks: bool
    ) -> TypeError | None:
        async def execute(
            left: Chunk[int] | None, right: Chunk[int] | None
        ) -> None:
            raise AssertionError("Invalid chunk replacement ran the operation")

        guarded = with_dependencies(execute, [replacement])
        try:
            await guarded(
                Chunk(resolve_any_iterable([1])) if two_chunks else None,
                Chunk(resolve_any_iterable([2])) if two_chunks else None,
            )
        except TypeError as error:
            return error
        return None

    @pytest.mark.parametrize("two_chunks", [False, True])
    @then("ambiguous or missing chunk arguments reject the dependency result")
    def test_replacement_target(self, rejected: TypeError | None) -> None:
        assert isinstance(rejected, TypeError)
        assert isinstance(rejected, FastSproutError)
        assert str(rejected) == (
            "A Chunk result requires exactly one Chunk argument"
        )


class CallableOperation:
    async def __call__(self) -> str:
        return "called"


class TestCallableInvocation:
    async def test_callable_metadata(self) -> None:
        # given
        operations: list[str] = []

        def record(operation: str) -> None:
            operations.append(operation)

        run = with_dependencies(CallableOperation(), [Depends(record)])

        # when
        result = await run()

        # then
        assert result == "called"
        assert operations == ["CallableOperation"]
