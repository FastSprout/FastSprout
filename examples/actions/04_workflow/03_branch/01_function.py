"""Choose workflow paths by the document class returned from classify.
Each branch accepts its own input type and the workflow returns their result union."""

import asyncio

from fastsprout.actions import Workflow, action
from fastsprout.core import BaseSchema


class DocumentSchema(BaseSchema):
    content: str


class TextDocumentSchema(DocumentSchema): ...


class EmptyDocumentSchema(DocumentSchema): ...


class IndexedDocumentSchema(BaseSchema):
    content: str


class RejectedDocumentSchema(BaseSchema):
    reason: str


@action
async def classify(
    document: DocumentSchema,
) -> TextDocumentSchema | EmptyDocumentSchema:
    if document.content.strip():
        return TextDocumentSchema(content=document.content)

    return EmptyDocumentSchema(content=document.content)


@action
async def index(
    document: TextDocumentSchema,
) -> IndexedDocumentSchema:
    return IndexedDocumentSchema(
        content=document.content,
    )


@action
async def reject(
    document: EmptyDocumentSchema,
) -> RejectedDocumentSchema:
    return RejectedDocumentSchema(
        reason="Document is empty",
    )


workflow = (
    Workflow(classify)
    .branch(TextDocumentSchema, index)
    .branch(EmptyDocumentSchema, reject)
)


async def main() -> None:
    async for indexed in workflow(DocumentSchema(content="FastSprout")):
        print(indexed)
    async for rejected in workflow(DocumentSchema(content="")):
        print(rejected)


if __name__ == "__main__":
    asyncio.run(main())
