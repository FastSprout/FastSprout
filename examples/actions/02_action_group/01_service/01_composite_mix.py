"""Assign a function action to a service and inject its document signer."""

import asyncio
from typing import assert_type

from pydantic import SecretStr

from fastsprout.actions import Service, action
from fastsprout.core import BaseSchema, Depends, Field


class DocumentSchema(BaseSchema):
    content: Field[str]


class RenderedDocumentSchema(BaseSchema):
    content: Field[bytes]


class SignedDocumentSchema(BaseSchema):
    content: Field[bytes]
    signature: Field[SecretStr]


@action
async def render_document(document: DocumentSchema) -> RenderedDocumentSchema:
    return RenderedDocumentSchema(content=document.content.encode())


@action
class DocumentSignerService:
    async def sign(self, content: bytes) -> SignedDocumentSchema:
        return SignedDocumentSchema(
            content=content,
            signature=SecretStr(f"signed:{len(content)}"),
        )


class DocumentService(Service):
    render = render_document
    signer: DocumentSignerService = Depends()


async def main() -> None:
    documents = DocumentService()
    document = DocumentSchema(content="FastSprout")

    rendered = await documents.render(document)
    assert_type(rendered, RenderedDocumentSchema)

    signed = await documents.signer.sign(rendered.content)
    assert_type(signed, SignedDocumentSchema)
    print(signed.content, signed.signature.get_secret_value())


if __name__ == "__main__":
    asyncio.run(main())
