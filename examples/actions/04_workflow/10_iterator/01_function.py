"""Nest async iterator workflows and consume their results lazily.
The stream also works as IteratorActionable and feeds each document to render.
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


async def load(request: DocumentRequestSchema) -> AsyncIterator[DocumentSchema]:
    for text in request.contents:
        await asyncio.sleep(0)
        print("Reading:", text)
        yield DocumentSchema(content=text)


async def render(document: DocumentSchema) -> RenderedDocumentSchema:
    return RenderedDocumentSchema(content=document.content.encode())


load_documents = Workflow(load)
nested = Workflow(load_documents)
stream: IteratorActionable[DocumentRequestSchema, DocumentSchema] = nested
workflow = Workflow(stream).then(render)


async def main() -> None:
    request = DocumentRequestSchema(contents=("Guide", "Reference"))
    documents = workflow(request)
    print("Stream ready; documents have not been read yet")
    async for document in documents:
        print(document)


if __name__ == "__main__":
    asyncio.run(main())
