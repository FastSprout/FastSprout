"""Compose a SequenceActionable class with a rendering action.
The renderer receives one document at a time from the sequence.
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


class LoadDocuments(SequenceActionable[DocumentRequestSchema, DocumentSchema]):
    async def __call__(
        self, payload: DocumentRequestSchema
    ) -> Sequence[DocumentSchema]:
        return tuple(DocumentSchema(content=text) for text in payload.contents)


class Render:
    async def __call__(
        self, document: DocumentSchema
    ) -> RenderedDocumentSchema:
        return RenderedDocumentSchema(content=document.content.encode())


workflow = Workflow(LoadDocuments()).then(Render())


async def main() -> None:
    request = DocumentRequestSchema(contents=("Guide", "Reference"))
    async for document in workflow(request):
        print(document)


if __name__ == "__main__":
    asyncio.run(main())
