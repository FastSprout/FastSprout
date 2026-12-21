"""Select pending tasks, read a page, and stream the same selection."""

import asyncio

from fastsprout.data import DataR
from fastsprout.data.backend.sql import SQLQuery

from ..data.common import TaskEntity, database
from ..data.quickstart import tasks


async def main() -> None:
    async with database():
        await tasks.create(TaskEntity(id=1, title="Write documentation"))
        await tasks.create(TaskEntity(id=2, title="Review documentation"))
        await tasks.create(
            TaskEntity(id=3, title="Ship release", completed=True)
        )

        pending = (
            SQLQuery(TaskEntity)
            .where(TaskEntity.completed.eq(False))
            .order_by(TaskEntity.id)
            .limit(1)
        )
        page = await tasks.list(pending)
        print("Matching tasks:", page.total)
        print("Page:", [task.title for task in page.items])

        async with DataR() as datar:
            async for task in datar.stream(pending):
                print("Streamed:", task.title)


if __name__ == "__main__":
    asyncio.run(main())
