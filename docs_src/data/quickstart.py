"""Create and retrieve a task using DataS's existing CRUD operations."""

import asyncio

from fastsprout.actions import DataS

from .common import TaskEntity, database

tasks = DataS(TaskEntity)


async def main() -> None:
    async with database():
        created = await tasks.create(
            TaskEntity(id=1, title="Write documentation")
        )
        print("Created:", created.id, created.title)
        found = await tasks.get(created.id)
        if found is not None:
            print("Found:", found.id, found.title)
        print("Missing:", await tasks.get(999))


if __name__ == "__main__":
    asyncio.run(main())
