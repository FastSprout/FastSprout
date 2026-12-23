from fastsprout.actions.service.datas.implementation.payloads import materialize
from fastsprout.core import FastSproutError, Field, dataclass
from fastsprout.data import DataR
from fastsprout.testing.core import given, then, when

from ..common import MemoryRecordEntity


@dataclass(kw_only=True)
class CyclicRecordEntity(MemoryRecordEntity):
    parent: Field["CyclicRecordEntity | None"] = Field(default=None)


class TestPayloadRelations:
    @given("a persisted entity whose relationship points to itself")
    def cyclic(self) -> CyclicRecordEntity:
        entity = CyclicRecordEntity(name="cycle")
        entity.parent = entity
        return entity

    @when("the cyclic relationship is prepared for an update")
    async def rejected(self, cyclic: CyclicRecordEntity) -> ValueError | None:
        try:
            await materialize(
                CyclicRecordEntity,
                cyclic,
                DataR(),
                creating=False,
                stored=cyclic,
            )
        except ValueError as error:
            return error
        return None

    @then("cycles fail explicitly instead of recursing indefinitely")
    def test_cycle(self, rejected: ValueError | None) -> None:
        assert isinstance(rejected, ValueError)
        assert isinstance(rejected, FastSproutError)
        assert str(rejected) == "Cyclic CRUD payload"
