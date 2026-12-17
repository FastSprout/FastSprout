"""Use actions and selected service methods as dependencies.
Service dependencies run before each public action. A function decorated
with @action exposes .dependency as a shortcut for Depends(action).
Exceptions stop the operation.
"""

import asyncio

from fastsprout.actions import Action, Service, action
from fastsprout.core import BaseSchema, Depends, Field


class DocumentSchema(BaseSchema):
    content: Field[str]


class CheckContent(Action[DocumentSchema, DocumentSchema]):
    async def __call__(self, document: DocumentSchema) -> DocumentSchema:
        if not document.content.strip():
            raise ValueError("Document content is required")
        print("Content checked:", document.content)
        return document


@action
async def check_access(document: DocumentSchema) -> None:
    print("Access checked:", document.content)


class DocumentChecksService(Service):
    access = check_access


checks = DocumentChecksService()
check_content = CheckContent()


class DocumentsService(Service):
    dependencies = (checks.access.dependency, Depends(check_content))

    @action
    async def publish(self, document: DocumentSchema) -> DocumentSchema:
        print("Published:", document.content)
        return document


@action(dependencies=[Depends(checks.access), Depends(check_content)])
async def archive(document: DocumentSchema) -> DocumentSchema:
    print("Archived:", document.content)
    return document


async def main() -> None:
    documents = DocumentsService()
    await documents.publish(DocumentSchema(content="Invoice"))
    await documents.publish(DocumentSchema(content="Receipt"))
    await archive(DocumentSchema(content="Invoice"))
    try:
        await documents.publish(DocumentSchema(content=""))
    except ValueError as error:
        print("Rejected:", error)


if __name__ == "__main__":
    asyncio.run(main())
