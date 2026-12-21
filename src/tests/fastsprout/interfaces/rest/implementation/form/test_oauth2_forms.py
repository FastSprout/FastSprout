"""Resolve native OAuth2 forms through FastSprout dependencies."""

from typing import Annotated

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    OAuth2PasswordRequestForm,
    OAuth2PasswordRequestFormStrict,
    Rest,
    rest,
)
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    label: str = "default"


class FormSchema(BaseSchema):
    value: str


def read_form(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    settings: CatalogSettings = Depends(),
) -> FormSchema:
    return FormSchema(value=f"{settings.label}/{form.username}")


def read_strict_form(
    form: Annotated[OAuth2PasswordRequestFormStrict, Depends()],
    settings: CatalogSettings = Depends(),
) -> FormSchema:
    return FormSchema(value=f"{settings.label}/{form.username}")


@rest.post("/form")
async def form(data: Annotated[FormSchema, Depends(read_form)]) -> FormSchema:
    return data


@rest.post("/strict-form")
async def strict_form(
    data: Annotated[FormSchema, Depends(read_strict_form)],
) -> FormSchema:
    return data


class Catalog(Facade):
    form = staticmethod(form)
    strict_form = staticmethod(strict_form)


@pytest.mark.parametrize("strict", [False, True])
async def test_core_dependency_resolves_native_form_and_module_settings(
    strict: bool,
) -> None:
    # given
    api = Rest()
    api.include(Module(Catalog, CatalogSettings(label="module")))
    path = "/api/catalog/v0/strict-form" if strict else "/api/catalog/v0/form"
    payload = {"username": "reader", "password": "demo"}

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        invalid = await client.post(path, data=payload)
        response = await client.post(
            path, data={**payload, "grant_type": "password"}
        )
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert invalid.status_code == (422 if strict else 200)
    assert response.json() == {"value": "module/reader"}
    assert (
        "application/x-www-form-urlencoded"
        in schema["paths"]["/strict-form" if strict else "/form"]["post"][
            "requestBody"
        ]["content"]
    )


async def test_native_override_of_nested_form() -> None:
    # given
    def replacement() -> OAuth2PasswordRequestForm:
        return OAuth2PasswordRequestForm(username="override", password="demo")

    api = Rest()
    api.include(Module(Catalog, CatalogSettings(label="module")))
    app = api.asgi(Boot(api))
    app.dependency_overrides[OAuth2PasswordRequestForm] = replacement

    # when
    async with TestRest(app) as client:
        response = await client.post("/api/catalog/v0/form")

    # then
    assert response.json() == {"value": "module/override"}
