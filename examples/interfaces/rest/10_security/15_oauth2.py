"""Read an authorization header using the OAuth2 base scheme.

The application must validate the supplied credentials.
"""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import OAuth2, Rest, Security, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

oauth2 = OAuth2()


class AuthorizationSchema(BaseSchema):
    supplied: bool


def read_authorization(
    header: Annotated[str, Security(oauth2)],
) -> AuthorizationSchema:
    return AuthorizationSchema(supplied=bool(header))


@rest.query
async def authorization(
    result: Annotated[AuthorizationSchema, Depends(read_authorization)],
) -> AuthorizationSchema:
    return result


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/15-oauth-2/v0/authorization",
            headers={"Authorization": "Bearer demo-token"},
        )
        response.raise_for_status()
        print(response.json())
        print(
            (await client.get("/api/15-oauth-2/v0/authorization")).status_code
        )


if __name__ == "__main__":
    asyncio.run(main())
