"""Consume a synchronous generator through an async workflow.
Each document is read and rendered before the next one is requested.
"""

import asyncio
from typing import Iterable, Iterator

from fastsprout.actions import Workflow
from fastsprout.core import BaseSchema
from fastsprout.core.action import IterableActionable


class DocumentRequestSchema(BaseSchema):
    contents: tuple[str, ...]


class DocumentSchema(BaseSchema):
    content: str


class RenderedDocumentSchema(BaseSchema):
    content: bytes


def documents_from(request: DocumentRequestSchema) -> Iterator[DocumentSchema]:
    for text in request.contents:
        print("Reading:", text)
        yield DocumentSchema(content=text)


async def load(request: DocumentRequestSchema) -> Iterable[DocumentSchema]:
    return documents_from(request)


async def render(document: DocumentSchema) -> RenderedDocumentSchema:
    return RenderedDocumentSchema(content=document.content.encode())


iterable: IterableActionable[DocumentRequestSchema, DocumentSchema] = load
workflow = Workflow(iterable).then(render)


async def main() -> None:
    request = DocumentRequestSchema(contents=("Guide", "Reference"))
    documents = workflow(request)
    print("Stream ready; documents have not been read yet")
    async for document in documents:
        print(document)


if __name__ == "__main__":
    asyncio.run(main())
