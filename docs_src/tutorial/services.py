"""Group the checked actions without reimplementing their bodies."""

import asyncio

from fastsprout.actions import Service

from ..quickstart import NewTaskSchema
from .shared_checks import prepare_task, preview_task


class TaskService(Service):
    prepare = prepare_task
    preview = preview_task


tasks = TaskService()


async def main() -> None:
    payload = NewTaskSchema(title="Write documentation")
    draft = await tasks.prepare(payload)
    print("Prepared:", draft.title)
    preview = await tasks.preview(payload)
    print("Preview:", preview.text)
    try:
        await tasks.preview(NewTaskSchema(title=""))
    except ValueError as error:
        print("Rejected:", error)


if __name__ == "__main__":
    asyncio.run(main())
