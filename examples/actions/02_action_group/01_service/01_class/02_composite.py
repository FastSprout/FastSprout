"""Group rendering and signing services on a Service subclass."""

import asyncio
from typing import assert_type

from fastsprout.actions import Service, action
from fastsprout.core import BaseSchema, Depends, Field


class DocumentSchema(BaseSchema):
    content: Field[str]


class RenderedDocumentSchema(BaseSchema):
    content: Field[bytes]


class SignedDocumentSchema(BaseSchema):
    content: Field[bytes]
    signature: Field[str]


class DocumentRendererService(Service):
    @action
    async def render(self, document: DocumentSchema) -> RenderedDocumentSchema:
        return RenderedDocumentSchema(content=document.content.encode())


class DocumentSignerService(Service):
    renderer: DocumentRendererService = Depends()

    @action
    async def sign(self, document: DocumentSchema) -> SignedDocumentSchema:
        content = (await self.renderer.render(document)).content

        return SignedDocumentSchema(
            content=content,
            signature=f"signed:{len(content)}",
        )


class DocumentService(Service):
    renderer: DocumentRendererService = Depends()
    signer: DocumentSignerService = Depends()


async def main() -> None:
    documents = DocumentService()
    document = DocumentSchema(content="FastSprout")

    content = await documents.renderer.render(document)
    assert_type(content, RenderedDocumentSchema)

    signed = await documents.signer.sign(document)
    assert_type(signed, SignedDocumentSchema)
    print(signed)


if __name__ == "__main__":
    asyncio.run(main())
