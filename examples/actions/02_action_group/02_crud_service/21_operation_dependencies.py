"""Let the injector create a Service for DataS operation dependencies.
Both access and audit use the same HeroChecksService instance within an operation.
The next operation gets a new instance. Deletion is rejected by the policy.
"""

import asyncio

from common import backend, database

from fastsprout.actions import DataS, Service, action
from fastsprout.actions.service.datas import DataSOperation
from fastsprout.core import UUID, Depends, Field, ReadField, uuid4
from fastsprout.data import DataR, sql
from fastsprout.data.backend.sql import SQLField


class HeroEntity(sql.SQLEntity[UUID]):
    __signpost__ = backend

    id: ReadField[UUID] = SQLField(default_factory=uuid4, primary_key=True)
    name: Field[str]


@action
class HeroChecksService(Service):
    def __init__(self, *, can_delete: bool = False) -> None:
        super().__init__()
        self.can_delete = can_delete
        print("Checks created")

    @action
    async def access(self, operation: DataSOperation = Depends()) -> None:
        print("Checking:", operation)
        if operation == "delete" and not self.can_delete:
            raise PermissionError("Deleting is forbidden")

    @action
    async def audit(self, operation: DataSOperation = Depends()) -> None:
        print("Allowed:", operation)


heroes = DataS(
    HeroEntity,
    dependencies=[
        Depends(HeroChecksService.access),
        Depends(HeroChecksService.audit),
    ],
)


async def main() -> None:
    async with database():
        async with DataR() as datar:
            created = await heroes.create(
                HeroEntity(name="Batman"), datar=datar
            )
            print("Created:", created.name)
            try:
                await heroes.delete(created.id, datar=datar)
            except PermissionError as error:
                print("Rejected:", error)
            print("Still exists:", await heroes.exists(created.id, datar=datar))


if __name__ == "__main__":
    asyncio.run(main())
