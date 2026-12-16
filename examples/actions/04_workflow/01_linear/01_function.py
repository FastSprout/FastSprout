"""Compose three typed actions in a linear workflow.
Each result becomes the next action input, including the rendered document."""

import asyncio

from fastsprout.actions import Workflow, action
from fastsprout.core import BaseSchema


class DocumentSchema(BaseSchema):
    content: str


class RenderedDocumentSchema(BaseSchema):
    content: bytes


@action
async def parse(document: DocumentSchema) -> DocumentSchema:
    return DocumentSchema(content=document.content.strip())


@action
async def validate(document: DocumentSchema) -> DocumentSchema:
    if not document.content:
        raise ValueError("Document is empty")

    return document


@action
async def render(document: DocumentSchema) -> RenderedDocumentSchema:
    return RenderedDocumentSchema(content=document.content.encode())


workflow = Workflow(parse).then(validate).then(render)


async def main() -> None:
    async for result in workflow(DocumentSchema(content="FastSprout")):
        print(result)


if __name__ == "__main__":
    asyncio.run(main())
