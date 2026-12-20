"""Connect the checked preparation action to a typed formatting step."""

import asyncio

from fastsprout.actions import Workflow, action

from ..quickstart import NewTaskSchema, TaskDraftSchema
from .shared_checks import prepare_task


@action
async def uppercase_title(draft: TaskDraftSchema) -> TaskDraftSchema:
    return TaskDraftSchema(title=draft.title.upper())


workflow = Workflow(prepare_task).then(uppercase_title)


async def main() -> None:
    async for draft in workflow(NewTaskSchema(title="  Write documentation  ")):
        print(draft.title)


if __name__ == "__main__":
    asyncio.run(main())
