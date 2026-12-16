"""Render and sign a document with methods on a Service subclass."""

import asyncio
from typing import assert_type

from fastsprout.actions import Service
from fastsprout.core import BaseSchema, Depends, Field


class DocumentSchema(BaseSchema):
    content: Field[str]


class SignedDocumentSchema(BaseSchema):
    content: Field[bytes]
    signature: Field[str]


class DocumentRenderer:
    async def render(self, document: DocumentSchema) -> bytes:
        return document.content.encode()


class Signer:
    async def sign(self, content: bytes) -> str:
        return f"signed:{len(content)}"


class DocumentService(Service):
    renderer: DocumentRenderer = Depends()
    signer: Signer = Depends()

    async def render(self, document: DocumentSchema) -> bytes:
        return await self.renderer.render(document)

    async def sign(self, document: DocumentSchema) -> SignedDocumentSchema:
        content = await self.render(document)

        return SignedDocumentSchema(
            content=content,
            signature=await self.signer.sign(content),
        )


async def main() -> None:
    documents = DocumentService()
    document = DocumentSchema(content="FastSprout")

    content = await documents.render(document)
    assert_type(content, bytes)

    signed = await documents.sign(document)
    assert_type(signed, SignedDocumentSchema)
    print(signed)


if __name__ == "__main__":
    asyncio.run(main())
