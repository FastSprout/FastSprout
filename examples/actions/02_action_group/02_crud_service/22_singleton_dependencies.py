"""Share an explicitly configured Service instance across DataS operations.
Depends(checks.access) and Depends(checks.audit) keep the supplied object.
This instance permits deletion and is reused for create, delete, and exists.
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


checks = HeroChecksService(can_delete=True)
heroes = DataS(
    HeroEntity,
    dependencies=[Depends(checks.access), Depends(checks.audit)],
)


async def main() -> None:
    async with database():
        async with DataR() as datar:
            created = await heroes.create(
                HeroEntity(name="Batman"), datar=datar
            )
            print("Created:", created.name)
            await heroes.delete(created.id, datar=datar)
            print("Deleted:", created.name)
            print("Still exists:", await heroes.exists(created.id, datar=datar))


if __name__ == "__main__":
    asyncio.run(main())
