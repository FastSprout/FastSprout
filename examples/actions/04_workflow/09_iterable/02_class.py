"""Use an IterableActionable class without collecting its generator.
The workflow reads and renders documents one at a time using async for.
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


class LoadDocuments(IterableActionable[DocumentRequestSchema, DocumentSchema]):
    def documents(
        self, payload: DocumentRequestSchema
    ) -> Iterator[DocumentSchema]:
        for text in payload.contents:
            print("Reading:", text)
            yield DocumentSchema(content=text)

    async def __call__(
        self, payload: DocumentRequestSchema
    ) -> Iterable[DocumentSchema]:
        return self.documents(payload)


class Render:
    async def __call__(
        self, document: DocumentSchema
    ) -> RenderedDocumentSchema:
        return RenderedDocumentSchema(content=document.content.encode())


workflow = Workflow(LoadDocuments()).then(Render())


async def main() -> None:
    request = DocumentRequestSchema(contents=("Guide", "Reference"))
    documents = workflow(request)
    print("Stream ready; documents have not been read yet")
    async for document in documents:
        print(document)


if __name__ == "__main__":
    asyncio.run(main())
