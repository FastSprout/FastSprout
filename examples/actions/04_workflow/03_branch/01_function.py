"""Choose workflow paths by the document class returned from classify.
Each branch accepts its own input type and the workflow returns their result union."""

import asyncio

from fastsprout.actions import Workflow, action
from fastsprout.core import BaseSchema


class DocumentSchema(BaseSchema):
    content: str


class TextDocument(DocumentSchema): ...


class EmptyDocument(DocumentSchema): ...


class IndexedDocumentSchema(BaseSchema):
    content: str


class RejectedDocumentSchema(BaseSchema):
    reason: str


@action
async def classify(
    document: DocumentSchema,
) -> TextDocument | EmptyDocument:
    if document.content.strip():
        return TextDocument(content=document.content)

    return EmptyDocument(content=document.content)


@action
async def index(
    document: TextDocument,
) -> IndexedDocumentSchema:
    return IndexedDocumentSchema(
        content=document.content,
    )


@action
async def reject(
    document: EmptyDocument,
) -> RejectedDocumentSchema:
    return RejectedDocumentSchema(
        reason="Document is empty",
    )


workflow = (
    Workflow(classify).branch(TextDocument, index).branch(EmptyDocument, reject)
)


async def main() -> None:
    async for indexed in workflow(DocumentSchema(content="FastSprout")):
        print(indexed)
    async for rejected in workflow(DocumentSchema(content="")):
        print(rejected)


if __name__ == "__main__":
    asyncio.run(main())
