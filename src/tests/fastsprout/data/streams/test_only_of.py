from fastsprout.data.entity import BaseEntity
from fastsprout.data.streams.implementation import SimpleAsyncEntityStream


class VehicleEntity(BaseEntity[int]):
    pass


class CarEntity(VehicleEntity):
    pass


class TruckEntity(VehicleEntity):
    pass


def make_fleet() -> list[VehicleEntity]:
    return [
        CarEntity(id=1),
        TruckEntity(id=2),
        CarEntity(id=3),
        TruckEntity(id=4),
        CarEntity(id=5),
    ]


async def test_only_of_narrows_to_subtype() -> None:
    stream = SimpleAsyncEntityStream(make_fleet())
    cars = await stream.only_of(CarEntity).to_list()

    assert [c.id for c in cars] == [1, 3, 5]
    assert all(isinstance(c, CarEntity) for c in cars)


async def test_views_after_one_materialization() -> None:
    # one pass over the source; views on the materialized list are free
    fleet = await SimpleAsyncEntityStream(make_fleet()).to_list()

    cars = await SimpleAsyncEntityStream(fleet).only_of(CarEntity).to_list()
    trucks = await SimpleAsyncEntityStream(fleet).only_of(TruckEntity).to_list()

    assert len(cars) == 3
    assert len(trucks) == 2


async def test_only_of_base_type_keeps_everything() -> None:
    stream = SimpleAsyncEntityStream(make_fleet())
    assert len(await stream.only_of(VehicleEntity).to_list()) == 5
