"""Expand a sequence action into an async stream of documents.
The next action renders each document separately.
"""

import asyncio
from typing import Sequence

from fastsprout.actions import Workflow
from fastsprout.core import BaseSchema
from fastsprout.core.action import SequenceActionable


class DocumentRequestSchema(BaseSchema):
    contents: tuple[str, ...]


class DocumentSchema(BaseSchema):
    content: str


class RenderedDocumentSchema(BaseSchema):
    content: bytes


async def load(request: DocumentRequestSchema) -> Sequence[DocumentSchema]:
    return tuple(DocumentSchema(content=text) for text in request.contents)


async def render(document: DocumentSchema) -> RenderedDocumentSchema:
    return RenderedDocumentSchema(content=document.content.encode())


sequence: SequenceActionable[DocumentRequestSchema, DocumentSchema] = load
workflow = Workflow(sequence).then(render)


async def main() -> None:
    request = DocumentRequestSchema(contents=("Guide", "Reference"))
    async for document in workflow(request):
        print(document)


if __name__ == "__main__":
    asyncio.run(main())
