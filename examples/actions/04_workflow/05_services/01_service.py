"""Build a workflow from typed methods of nested action services.
The document passes from preparation through rendering to signing."""

import asyncio

from fastsprout.actions import Workflow, action
from fastsprout.core import BaseSchema, Depends


class DocumentSchema(BaseSchema):
    content: str


class RenderedDocumentSchema(BaseSchema):
    content: bytes


class SignedDocumentSchema(BaseSchema):
    content: bytes
    signature: str


@action
class DocumentRendererService:
    @action
    async def render(
        self,
        document: DocumentSchema,
    ) -> RenderedDocumentSchema:
        return RenderedDocumentSchema(content=document.content.encode())


@action
class DocumentSignerService:
    @action
    async def sign(
        self,
        document: RenderedDocumentSchema,
    ) -> SignedDocumentSchema:
        return SignedDocumentSchema(
            content=document.content,
            signature=f"signed:{len(document.content)}",
        )


@action
class DocumentService:
    renderer: DocumentRendererService = Depends()
    signer: DocumentSignerService = Depends()

    @action
    async def prepare(
        self,
        document: DocumentSchema,
    ) -> DocumentSchema:
        return DocumentSchema(
            content=document.content.strip(),
        )


documents = DocumentService()

workflow = (
    Workflow(documents.prepare)
    .then(documents.renderer.render)
    .then(documents.signer.sign)
)


async def main() -> None:
    async for signed in workflow(DocumentSchema(content="FastSprout")):
        print(signed)


if __name__ == "__main__":
    asyncio.run(main())
