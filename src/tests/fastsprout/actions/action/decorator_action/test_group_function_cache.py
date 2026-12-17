import asyncio
import gc
from types import ModuleType
from typing import Annotated
from weakref import ref

from fastsprout.actions import FunctionAction, Service, action
from fastsprout.core import Depends


async def test_declared_group_method_accepts_any_receiver_name() -> None:
    # given
    module = ModuleType("group_receiver_example")
    module.__dict__["action"] = action
    exec(
        "@action\n"
        "class Catalog:\n"
        "    prefix = 'hello '\n"
        "    @action\n"
        "    async def greet(this, name):\n"
        "        return this.prefix + name\n",
        module.__dict__,
    )

    # when
    result = await module.Catalog().greet("world")

    # then
    assert result == "hello world"


async def test_static_action_resolves_its_dependencies_in_a_group() -> None:
    # given
    def provide() -> int:
        return 7

    @action
    class CatalogService:
        @staticmethod
        @action
        async def lookup(value: int = Depends(provide)) -> int:
            return value

    # when
    result = await CatalogService().lookup()

    # then
    assert result == 7


async def test_group_function_dependency_is_cached_per_instance() -> None:
    calls: list[str] = []

    def check() -> None:
        calls.append("check")

    @action
    async def lookup() -> int:
        calls.append("lookup")
        return 42

    assert isinstance(lookup, FunctionAction)

    class CatalogService(Service):
        read = lookup

    first = CatalogService(dependencies=[Depends(check)])
    second = CatalogService(dependencies=[Depends(check)])

    @action
    async def use(
        left: Annotated[int, first.read.dependency] = 0,
        repeated: Annotated[int, first.read.dependency] = 0,
        right: Annotated[int, second.read.dependency] = 0,
    ) -> int:
        return left + repeated + right

    assert await use() == 126
    assert calls == ["check", "lookup", "check", "lookup"]


async def test_group_function_dependency_is_isolated_per_invocation() -> None:
    # given
    calls = 0

    @action
    async def lookup() -> int:
        nonlocal calls
        calls += 1
        result = calls
        await asyncio.sleep(0)
        return result

    assert isinstance(lookup, FunctionAction)

    class CatalogService(Service):
        read = lookup

    catalog = CatalogService(dependencies=[Depends(lambda: None)])

    @action
    async def use(
        left: Annotated[int, catalog.read.dependency] = 0,
        right: Annotated[int, catalog.read.dependency] = 0,
    ) -> int:
        return left + right

    # when
    results = await asyncio.gather(use(), use())

    # then
    assert sorted(results) == [2, 4]
    assert calls == 2


async def test_group_function_respects_disabled_dependency_cache() -> None:
    calls = 0

    @action
    async def lookup() -> int:
        nonlocal calls
        calls += 1
        return calls

    assert isinstance(lookup, FunctionAction)

    class CatalogService(Service):
        read = lookup

    catalog = CatalogService(dependencies=[Depends(lambda: None)])

    @action
    async def use(
        first: int = Depends(catalog.read, use_cache=False),
        second: int = Depends(catalog.read, use_cache=False),
    ) -> tuple[int, int]:
        return first, second

    assert await use() == (1, 2)
    assert calls == 2


async def test_group_function_tracks_changed_dependencies() -> None:
    calls: list[str] = []

    def before() -> None:
        calls.append("before")

    def after() -> None:
        calls.append("after")

    @action
    async def lookup() -> None:
        pass

    assert isinstance(lookup, FunctionAction)

    class CatalogService(Service):
        read = lookup

    catalog = CatalogService(dependencies=[Depends(before)])
    previous = catalog.read
    catalog.dependencies = [Depends(after)]
    current = catalog.read

    await previous()
    await current()
    assert calls == ["before", "after"]


def test_group_function_does_not_keep_unreachable_group_alive() -> None:
    @action
    async def lookup() -> None:
        pass

    assert isinstance(lookup, FunctionAction)

    class CatalogService(Service):
        read = lookup
        saved: object

    catalog = CatalogService(dependencies=[Depends(lambda: None)])
    first = catalog.read
    catalog.dependencies = [Depends(lambda: None)]
    second = catalog.read
    catalog.saved = (first, second)
    reference = ref(catalog)
    first_reference, second_reference = ref(first), ref(second)

    del catalog, first, second
    gc.collect()
    assert reference() is None
    assert first_reference() is None
    assert second_reference() is None


def test_group_function_supports_slotted_groups_without_weakrefs() -> None:
    @action
    async def lookup() -> None:
        pass

    @action
    class CatalogService:
        __slots__ = ("dependencies", "saved")
        read = lookup

        def __init__(self) -> None:
            self.dependencies = [Depends(lambda: None)]
            self.saved: object = None

        def __eq__(self, other: object) -> bool:
            return self is other

    catalog = CatalogService()
    bound = catalog.read
    assert catalog.read is bound
    catalog.saved = bound
    reference = ref(bound)

    del catalog, bound
    gc.collect()
    assert reference() is None


def test_action_preserves_slotted_class_identity() -> None:
    # given
    class Catalog:
        __slots__ = ()

    # when
    decorated = action(Catalog)

    # then
    assert decorated is Catalog


def test_action_does_not_repeat_subclass_hooks() -> None:
    # given
    labels: list[str] = []

    class Base:
        __slots__ = ()

        def __init_subclass__(cls, *, label: str) -> None:
            super().__init_subclass__()
            labels.append(label)

    class Catalog(Base, label="catalog"):
        __slots__ = ()

    # when
    decorated = action(Catalog)

    # then
    assert decorated is Catalog
    assert labels == ["catalog"]


async def test_group_function_reuses_restored_dependencies() -> None:
    # given
    calls = 0

    @action
    async def lookup() -> int:
        nonlocal calls
        calls += 1
        return calls

    assert isinstance(lookup, FunctionAction)

    class CatalogService(Service):
        read = lookup

    first, second = Depends(lambda: None), Depends(lambda: None)
    catalog = CatalogService(dependencies=[first])
    previous = catalog.read
    catalog.dependencies = [second]
    current = catalog.read
    catalog.dependencies = [first]
    restored = catalog.read

    @action
    async def use(
        before: Annotated[int, previous.dependency] = 0,
        after: Annotated[int, restored.dependency] = 0,
    ) -> int:
        return before + after

    # when
    result = await use()

    # then
    assert current is not previous
    assert restored is previous
    assert result == 2
    assert calls == 1
