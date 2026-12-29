"""Exercise REST contract behavior for optional and incompatible inputs."""

from inspect import Parameter
from unittest.mock import patch

import fastsprout.testing.interfaces.datas_helpers as helpers
from fastsprout.actions import DataS
from fastsprout.core import BaseSchema, Field, ReadField, Schema, dataclass
from fastsprout.data.entity import Entitieable
from fastsprout.interfaces.rest import FastAPI
from fastsprout.testing.core import pytest
from fastsprout.testing.interfaces import (
    BaseTestRESTDataS,
    RESTClient,
    TestREST,
)
from tests.fastsprout.testing.actions.entities import BookEntity


class EmptySchema(BaseSchema): ...


class TitleSchema(BaseSchema):
    title: Field[str] = Field(min_length=1, max_length=4)


class RestrictedTitleSchema(BaseSchema):
    title: Field[str] = Field(min_length=2, max_length=4)


@dataclass
class PlainSchema(Schema):
    title: str


@dataclass(kw_only=True)
class StringEntity(Entitieable[str, None]):
    id: ReadField[str]


def test_unrestricted_field_only_checks_its_presence() -> None:
    parameter = Parameter("value", Parameter.KEYWORD_ONLY, annotation=object)
    assert list(
        helpers.invalid_parameter({"value": "anything"}, parameter, "value")
    ) == [("value", {})]


def test_boundaries_rejected_by_other_constraints_are_not_sent() -> None:
    entity = BookEntity(title="abc")
    with patch.object(
        helpers,
        "model_validator",
        return_value=RestrictedTitleSchema.model_validate,
    ):
        bodies = list(helpers.valid_boundaries(entity, TitleSchema))
    assert bodies
    assert all(body["title"] != "a" for body in bodies)


@pytest.mark.asyncio
async def test_empty_request_schema_has_no_invalid_field_cases() -> None:
    async with RESTClient() as client:
        with pytest.raises(pytest.skip.Exception, match="No request fields"):
            await helpers.check_invalid_bodies(
                client, "/books", BookEntity(title="a"), EmptySchema
            )


@pytest.mark.asyncio
async def test_invalid_request_check_detects_a_route_accepting_bad_inputs() -> (
    None
):
    app = FastAPI()

    @app.post("/books")
    async def accept_request() -> None: ...

    async with TestREST(app) as client:
        with pytest.raises(AssertionError):
            await helpers.check_invalid_bodies(
                client, "/books", BookEntity(title="a"), BookEntity
            )


@pytest.mark.asyncio
async def test_non_validated_schema_skips_boundary_checks() -> None:
    async with RESTClient() as client:
        with pytest.raises(pytest.skip.Exception, match="does not expose"):
            await helpers.check_boundaries(
                client,
                "/books",
                BookEntity(title="a"),
                PlainSchema,
                DataS(BookEntity),
            )


@pytest.mark.asyncio
async def test_string_identifier_has_no_universally_invalid_string() -> None:
    async with RESTClient() as client:
        with pytest.raises(
            pytest.skip.Exception, match="accepts arbitrary strings"
        ):
            await BaseTestRESTDataS[StringEntity]().test_get_rest_invalid_id(
                (client, "/items"), StringEntity(id="key")
            )
