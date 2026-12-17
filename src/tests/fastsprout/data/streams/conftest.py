import random
from collections.abc import AsyncIterable, Callable
from uuid import uuid4

from fastsprout.core import IdentificatorType
from fastsprout.data.entity import BaseEntity, Entitieable

__all__ = [
    "RANGE_START_END",
    "TestEntityIntEntity",
    "TestEntityStrEntity",
    "TestEntityUUIDEntity",
    "build_test_entity_int",
    "build_test_entity_str",
    "build_test_entity_uuid",
    "make_async_entity_range",
    "make_async_range",
    "make_entity_range",
    "make_range",
]

RANGE_START_END = (0, 10)


def make_range[T, R](
    type: Callable[[type[T]], R],
    start=RANGE_START_END[0],
    end=RANGE_START_END[1],
):
    return map(type, range(start, end))  # pyright: ignore[reportArgumentType]


def make_async_range[T, R](
    type: Callable[[type[T]], R],
    start=RANGE_START_END[0],
    end=RANGE_START_END[1],
):
    async def wrapper() -> AsyncIterable[R]:
        for item in map(type, range(start, end)):  # pyright: ignore[reportArgumentType]
            yield item

    return wrapper()


class TestEntityIntEntity(BaseEntity[int]):
    __test__ = False


class TestEntityStrEntity(BaseEntity[str]):
    __test__ = False


class TestEntityUUIDEntity(BaseEntity[IdentificatorType]):
    __test__ = False


def build_test_entity_int() -> TestEntityIntEntity:
    return TestEntityIntEntity(id=random.randint(1, 1_000_000))


def build_test_entity_str() -> TestEntityStrEntity:
    return TestEntityStrEntity(id=str(random.randint(1, 1_000_000)))


def build_test_entity_uuid() -> TestEntityUUIDEntity:
    return TestEntityUUIDEntity(id=uuid4())


def make_entity_range[E: Entitieable](
    builder: Callable[[], E] = build_test_entity_int,
    start=RANGE_START_END[0],
    end=RANGE_START_END[1],
):
    return (builder() for _ in range(start, end))


def make_async_entity_range[E: Entitieable](
    builder: Callable[[], E] = build_test_entity_int,
    start=RANGE_START_END[0],
    end=RANGE_START_END[1],
):
    async def wrapper() -> AsyncIterable[E]:
        for _ in range(start, end):
            yield builder()

    return wrapper()
