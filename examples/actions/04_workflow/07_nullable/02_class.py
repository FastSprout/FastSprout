"""Use a NullableActionable class as a workflow step.
A missing document produces no elements, so the next action does not run.
"""

import asyncio

from fastsprout.actions import Workflow
from fastsprout.core import BaseSchema
from fastsprout.core.action import NullableActionable


class DocumentRequestSchema(BaseSchema):
    name: str


class DocumentSchema(BaseSchema):
    content: str


class FindDocument(NullableActionable[DocumentRequestSchema, DocumentSchema]):
    async def __call__(
        self, payload: DocumentRequestSchema
    ) -> DocumentSchema | None:
        if payload.name == "guide":
            return DocumentSchema(content="FastSprout")
        return None


class Render:
    async def __call__(self, document: DocumentSchema) -> DocumentSchema:
        return DocumentSchema(content=document.content.upper())


lookup = Workflow(FindDocument()).then(Render())


async def main() -> None:
    for name in ("guide", "missing"):
        print("Looking up:", name)
        async for document in lookup(DocumentRequestSchema(name=name)):
            print(document)


if __name__ == "__main__":
    asyncio.run(main())
