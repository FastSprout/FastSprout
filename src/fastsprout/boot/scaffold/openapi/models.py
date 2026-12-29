"""Read local OpenAPI 3 JSON without resolving external references."""

import keyword
import re
from typing import Literal

from pydantic import BaseModel, Field

from fastsprout.core import BaseSchema, FastSproutError

__all__ = [
    "Document",
    "Operation",
    "Parameter",
    "Shape",
    "identifier",
    "schema_name",
]


def identifier(value: str) -> str:
    name = re.sub(
        r"(?<=[a-z0-9])(?=[A-Z])", "_", value.replace("-", "_")
    ).lower()
    if (
        not name.isidentifier()
        or name.startswith("_")
        or keyword.iskeyword(name)
        or hasattr(BaseSchema, name)
    ):
        raise FastSproutError(f"Invalid Python identifier for {value!r}")
    return name


def schema_name(value: str) -> str:
    name = "".join(word.capitalize() for word in identifier(value).split("_"))
    return name.removesuffix("Schema") + "Schema"


class Shape(BaseModel, allow_inf_nan=False, extra="forbid"):
    title: str | None = None
    description: str | None = None
    example: object = None
    examples: list[object] = []
    type: str | None = None
    ref: str | None = Field(None, alias="$ref")
    properties: dict[str, "Shape"] = {}
    required: list[str] = []
    items: "Shape | None" = None
    nullable: bool = False
    minimum: int | float | None = None
    maximum: int | float | None = None
    min_length: int | None = Field(None, alias="minLength")
    max_length: int | None = Field(None, alias="maxLength")
    default: str | int | float | bool | None = None


class Parameter(BaseModel, populate_by_name=True):
    name: str
    location: Literal["path", "query", "body"] = Field(validation_alias="in")
    required: bool = False
    shape: Shape = Field(alias="schema")


class Media(BaseModel):
    shape: Shape = Field(alias="schema")


class Payload(BaseModel):
    content: dict[str, Media] = {}
    required: bool = False

    def request_shape(self, path: str) -> Shape:
        if not self.required:
            raise FastSproutError(f"Expected a required JSON body for {path}")
        return self.json_shape()

    def json_shape(self) -> Shape:
        if set(self.content) != {"application/json"}:
            raise FastSproutError("Expected application/json content")
        return self.content["application/json"].shape


class Operation(BaseModel):
    security: list[object] = Field(default_factory=list, max_length=0)
    operation_id: str | None = Field(None, alias="operationId")
    parameters: list[Parameter] = []
    body: Payload | None = Field(None, alias="requestBody")
    responses: dict[str, Payload]


class Document(BaseModel):
    security: list[object] = Field(default_factory=list, max_length=0)
    openapi: str = Field(pattern=r"^3\.[01]\.\d+$")
    paths: dict[str, dict[str, Operation | list[Parameter] | str]]
    components: dict[str, object] = {}
