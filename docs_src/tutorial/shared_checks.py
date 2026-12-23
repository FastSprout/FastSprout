"""Reuse a title check in two actions and reject an empty title."""

import asyncio

from fastsprout.actions import action
from fastsprout.core import BaseSchema, Depends

from ..quickstart import NewTaskSchema, TaskDraftSchema
from ..quickstart import prepare_task as normalize_task


async def require_title(payload: NewTaskSchema) -> None:
    if not payload.title.strip():
        raise ValueError("Task title cannot be empty")


@action(dependencies=[Depends(require_title)])
async def prepare_task(payload: NewTaskSchema) -> TaskDraftSchema:
    return await normalize_task(payload)


class TaskPreviewSchema(BaseSchema):
    text: str


@action(dependencies=[Depends(require_title)])
async def preview_task(payload: NewTaskSchema) -> TaskPreviewSchema:
    draft = await normalize_task(payload)
    return TaskPreviewSchema(text=f"Task: {draft.title}")


async def main() -> None:
    payload = NewTaskSchema(title="  Write documentation  ")
    draft = await prepare_task(payload)
    print("Prepared:", draft.title)
    preview = await preview_task(payload)
    print("Preview:", preview.text)
    try:
        await prepare_task(NewTaskSchema(title="   "))
    except ValueError as error:
        print("Rejected:", error)


if __name__ == "__main__":
    asyncio.run(main())
