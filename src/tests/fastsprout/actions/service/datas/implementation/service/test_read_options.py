"""Configure read schemas on data services."""

import pytest

from fastsprout.actions import DataS
from fastsprout.actions.service.datas.types import DataSConfiguration
from fastsprout.core import FastSproutError

from ...common import Record, RecordCreateSchema, RecordRead, RecordWrite


def test_read_schema_inheritance_and_overrides() -> None:
    # given
    class RecordsService(DataS[Record, RecordRead]):
        config = DataS.options(
            read_schema=RecordRead, create_schema=RecordCreateSchema
        )

    class InheritedService(RecordsService): ...

    class FlexibleRecordsService(DataS[Record, Record | RecordRead]):
        config: DataSConfiguration[Record, Record | RecordRead] = DataS.options(
            read_schema=RecordRead
        )

    # when
    configured = RecordsService()
    inherited = InheritedService()
    overridden = FlexibleRecordsService(read=Record)
    disabled = RecordsService(read=None)

    # then
    assert configured.read_schema is inherited.read_schema is RecordRead
    assert configured.create_schema is RecordCreateSchema
    assert overridden.read_schema is Record
    assert "get" not in disabled.operations


def test_read_schema_can_be_disabled_in_options() -> None:
    # given
    class RecordsService(DataS[Record]):
        config = DataS.options(read_schema=None)

    # when
    service = RecordsService()
    overridden = RecordsService(read=Record)

    # then
    assert "get" not in service.operations
    assert "delete" in service.operations
    assert "get" in overridden.operations


async def test_read_schema_projects_direct_results(
    records: DataS[Record],
) -> None:
    # given
    class RecordsService(DataS[Record, RecordRead]):
        config = DataS.options(read_schema=RecordRead)

    service = RecordsService()
    entity = await records.create(Record(name="Book"))

    # when
    result = await service.get(entity.id)

    # then
    assert isinstance(result, RecordRead)
    assert result.name == "Book"


def test_read_schema_rejects_a_write_only_dto() -> None:
    # given
    class RecordsService(DataS[Record, RecordWrite]):
        config = DataS.options(read_schema=RecordWrite)

    # when
    with pytest.raises(FastSproutError) as failure:
        RecordsService()

    # then
    assert "read DTO" in str(failure.value)


@pytest.mark.parametrize("read_schema", [int, "invalid", 7])
def test_invalid_read_schema_is_rejected(read_schema: type[RecordRead]) -> None:
    # when
    with pytest.raises(FastSproutError) as failure:
        DataS.options(read_schema=read_schema)

    # then
    assert "read_schema must be" in str(failure.value)
