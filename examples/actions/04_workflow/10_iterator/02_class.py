"""Nest workflows built from an IteratorActionable class.
Each document passes through the nested workflow to a rendering action.
"""

import asyncio
from typing import AsyncIterator

from fastsprout.actions import Workflow
from fastsprout.core import BaseSchema
from fastsprout.core.action import IteratorActionable


class DocumentRequestSchema(BaseSchema):
    contents: tuple[str, ...]


class DocumentSchema(BaseSchema):
    content: str


class RenderedDocumentSchema(BaseSchema):
    content: bytes


class LoadDocuments(IteratorActionable[DocumentRequestSchema, DocumentSchema]):
    async def __call__(
        self, payload: DocumentRequestSchema
    ) -> AsyncIterator[DocumentSchema]:
        for text in payload.contents:
            await asyncio.sleep(0)
            print("Reading:", text)
            yield DocumentSchema(content=text)


class Render:
    async def __call__(
        self, document: DocumentSchema
    ) -> RenderedDocumentSchema:
        return RenderedDocumentSchema(content=document.content.encode())


load_documents = Workflow(LoadDocuments())
workflow = Workflow(load_documents).then(Render())


async def main() -> None:
    request = DocumentRequestSchema(contents=("Guide", "Reference"))
    documents = workflow(request)
    print("Stream ready; documents have not been read yet")
    async for document in documents:
        print(document)


if __name__ == "__main__":
    asyncio.run(main())
