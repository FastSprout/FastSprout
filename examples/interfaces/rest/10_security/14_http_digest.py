"""Read a Digest authorization header.

HTTPDigest parses the header; the application must verify the credentials.
"""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    HTTPAuthorizationCredentials,
    HTTPDigest,
    Rest,
    Security,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

digest = HTTPDigest()


class DigestSchema(BaseSchema):
    scheme: str


def read_digest(
    credentials: Annotated[HTTPAuthorizationCredentials, Security(digest)],
) -> DigestSchema:
    return DigestSchema(scheme=credentials.scheme)


@rest.query
async def scheme(
    data: Annotated[DigestSchema, Depends(read_digest)],
) -> DigestSchema:
    return data


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/14-http-digest/v0/scheme",
            headers={"Authorization": 'Digest username="reader"'},
        )
        response.raise_for_status()
        print(response.json())
        print((await client.get("/api/14-http-digest/v0/scheme")).status_code)


if __name__ == "__main__":
    asyncio.run(main())
