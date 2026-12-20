"""Prepare one typed task draft and print its result."""

import asyncio

from fastsprout.actions import action
from fastsprout.core import BaseSchema


class NewTaskSchema(BaseSchema):
    title: str


class TaskDraftSchema(BaseSchema):
    title: str


@action
async def prepare_task(payload: NewTaskSchema) -> TaskDraftSchema:
    return TaskDraftSchema(title=payload.title.strip())


async def main() -> None:
    draft = await prepare_task(NewTaskSchema(title="  Write documentation  "))
    print(draft.title)


if __name__ == "__main__":
    asyncio.run(main())
