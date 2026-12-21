"""Compare OAuth2 password forms with and without a required grant type.

The forms validate input; the application must authenticate the user.
"""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    OAuth2PasswordRequestForm,
    OAuth2PasswordRequestFormStrict,
    Rest,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class FormSchema(BaseSchema):
    username: str


def read_form(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> FormSchema:
    return FormSchema(username=form.username)


def read_strict_form(
    form: Annotated[OAuth2PasswordRequestFormStrict, Depends()],
) -> FormSchema:
    return FormSchema(username=form.username)


@rest.post("/form")
async def form(data: Annotated[FormSchema, Depends(read_form)]) -> FormSchema:
    return data


@rest.post("/strict-form")
async def strict_form(
    data: Annotated[FormSchema, Depends(read_strict_form)],
) -> FormSchema:
    return data


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        payload = {"username": "reader", "password": "demo"}
        response = await client.post(
            "/api/16-oauth-2-password-forms/v0/form", data=payload
        )
        response.raise_for_status()
        print(response.json())
        invalid = await client.post(
            "/api/16-oauth-2-password-forms/v0/strict-form", data=payload
        )
        print(invalid.status_code)
        response = await client.post(
            "/api/16-oauth-2-password-forms/v0/strict-form",
            data={**payload, "grant_type": "password"},
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
