"""A nullable action emits one document or no elements.
When find returns None, the render step does not run.
"""

import asyncio

from fastsprout.actions import Workflow
from fastsprout.core import BaseSchema
from fastsprout.core.action import NullableActionable


class DocumentRequestSchema(BaseSchema):
    name: str


class DocumentSchema(BaseSchema):
    content: str


async def find(request: DocumentRequestSchema) -> DocumentSchema | None:
    if request.name == "guide":
        return DocumentSchema(content="FastSprout")
    return None


async def render(document: DocumentSchema) -> DocumentSchema:
    return DocumentSchema(content=document.content.upper())


nullable: NullableActionable[DocumentRequestSchema, DocumentSchema] = find
lookup = Workflow(nullable).then(render)


async def main() -> None:
    for name in ("guide", "missing"):
        print("Looking up:", name)
        async for document in lookup(DocumentRequestSchema(name=name)):
            print(document)


if __name__ == "__main__":
    asyncio.run(main())
