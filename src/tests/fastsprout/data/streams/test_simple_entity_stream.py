from .base_test_simple_entity_stream import BaseTestSimpleAsyncEntityStream
from .conftest import (
    TestEntityIntEntity,
    TestEntityStrEntity,
    TestEntityUUIDEntity,
    build_test_entity_int,
    build_test_entity_str,
    build_test_entity_uuid,
    make_async_entity_range,
    make_entity_range,
)


class TestSimpleAsyncEntityStreamIntSync(
    BaseTestSimpleAsyncEntityStream[TestEntityIntEntity]
):
    entity_type = TestEntityIntEntity
    entity_builder = staticmethod(build_test_entity_int)
    range_generator = staticmethod(make_entity_range)


class TestSimpleAsyncEntityStreamIntAsync(
    BaseTestSimpleAsyncEntityStream[TestEntityIntEntity]
):
    entity_type = TestEntityIntEntity
    entity_builder = staticmethod(build_test_entity_int)
    range_generator = staticmethod(make_async_entity_range)


class TestSimpleAsyncEntityStreamStrSync(
    BaseTestSimpleAsyncEntityStream[TestEntityStrEntity]
):
    entity_type = TestEntityStrEntity
    entity_builder = staticmethod(build_test_entity_str)
    range_generator = staticmethod(make_entity_range)


class TestSimpleAsyncEntityStreamStrAsync(
    BaseTestSimpleAsyncEntityStream[TestEntityStrEntity]
):
    entity_type = TestEntityStrEntity
    entity_builder = staticmethod(build_test_entity_str)
    range_generator = staticmethod(make_async_entity_range)


class TestSimpleAsyncEntityStreamUUIDSync(
    BaseTestSimpleAsyncEntityStream[TestEntityUUIDEntity]
):
    entity_type = TestEntityUUIDEntity
    entity_builder = staticmethod(build_test_entity_uuid)
    range_generator = staticmethod(make_entity_range)


class TestSimpleAsyncEntityStreamUUIDAsync(
    BaseTestSimpleAsyncEntityStream[TestEntityUUIDEntity]
):
    entity_type = TestEntityUUIDEntity
    entity_builder = staticmethod(build_test_entity_uuid)
    range_generator = staticmethod(make_async_entity_range)
