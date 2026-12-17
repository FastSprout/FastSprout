"""Combine a function action, a class action, and a nested service.

The Service subclass uses those actions in its own methods.
"""

import asyncio
from typing import assert_type

from fastsprout.actions import Action, Service, action
from fastsprout.core import BaseSchema, Depends, Field


class DocumentSchema(BaseSchema):
    content: Field[str]


class RenderedDocumentSchema(BaseSchema):
    content: Field[bytes]


class VerificationSchema(BaseSchema):
    valid: bool


class SignedDocumentSchema(BaseSchema):
    content: Field[bytes]
    signature: Field[str]


@action
async def render_document(document: DocumentSchema) -> RenderedDocumentSchema:
    return RenderedDocumentSchema(content=document.content.encode())


class SignDocument(Action[RenderedDocumentSchema, SignedDocumentSchema]):
    async def __call__(
        self, document: RenderedDocumentSchema
    ) -> SignedDocumentSchema:
        return SignedDocumentSchema(
            content=document.content,
            signature=f"signed:{len(document.content)}",
        )


class DocumentVerifierService(Service):
    @action
    async def verify(
        self, document: SignedDocumentSchema
    ) -> VerificationSchema:
        return VerificationSchema(
            valid=document.signature == f"signed:{len(document.content)}"
        )


class DocumentService(Service):
    render = render_document
    sign: SignDocument = Depends()
    verifier: DocumentVerifierService = Depends()

    @action
    async def prepare(self, document: DocumentSchema) -> SignedDocumentSchema:
        content = await self.render(document)
        return await self.sign(content)


async def main() -> None:
    documents = DocumentService()
    document = DocumentSchema(content="FastSprout")

    content = await documents.render(document)
    assert_type(content, RenderedDocumentSchema)

    signed = await documents.sign(content)
    assert_type(signed, SignedDocumentSchema)

    verified = await documents.verifier.verify(signed)
    assert_type(verified, VerificationSchema)

    prepared = await documents.prepare(document)
    assert_type(prepared, SignedDocumentSchema)
    print(prepared)
    print("Verified:", verified.valid)


if __name__ == "__main__":
    asyncio.run(main())
