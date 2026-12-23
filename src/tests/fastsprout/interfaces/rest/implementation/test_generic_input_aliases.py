"""Default routes classify generic aliases by their resolved input type."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Body, File, Query, Request, UploadFile
from fastapi.testclient import TestClient
from pydantic import BaseModel

import fastsprout.interfaces.rest.implementation.path_validation as path_validation
from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

type Identity[T] = T
type Nested[T] = Identity[T]
type Items[T] = list[T]
type QueryItems[T] = Annotated[list[T], Query(min_length=2)]
type Recursive[T] = Recursive[T] | None  # pyright: ignore[reportGeneralTypeIssues]


class Payload(BaseModel):
    value: int


@rest.post()
async def submit(data: Nested[Payload]) -> int:
    return data.value


@rest.post()
async def total(values: Items[int]) -> int:
    return sum(values)


@rest.post()
async def upload(file: Identity[UploadFile]) -> int:
    return len(await file.read())


@rest.post()
async def uploads(files: Items[UploadFile]) -> int:
    return sum([len(await file.read()) for file in files])


@rest.post()
async def optional_upload(file: Identity[UploadFile] | None = None) -> int:
    return len(await file.read()) if file else 0


@rest.post()
async def explicit_uploads(files: Annotated[Items[UploadFile], File()]) -> int:
    return sum([len(await file.read()) for file in files])


@rest.post()
async def nested_uploads(files: list[Identity[UploadFile]]) -> int:
    return sum([len(await file.read()) for file in files])


@rest.post()
async def nested_explicit_uploads(
    files: Annotated[list[Identity[UploadFile]], File(alias="attachments")],
) -> int:
    return sum([len(await file.read()) for file in files])


@rest.query
async def path(request: Identity[Request]) -> str:
    return request.url.path


@rest.post()
async def optional(data: Nested[Payload] | None = None) -> int:
    return data.value if data else 0


@rest.post()
async def required(data: Nested[Payload] | None) -> int:
    return data.value if data else 0


@rest.post()
async def embedded(data: Annotated[Nested[Payload], Body(embed=True)]) -> int:
    return data.value


@rest.query
async def queried(value: Annotated[Nested[int], Query()]) -> int:
    return value


@rest.query
async def filtered(values: Annotated[Items[int], Query(min_length=2)]) -> int:
    return sum(values)


@rest.query
async def selected(values: Items[int] = Query()) -> int:  # noqa: B008
    return sum(values)


@rest.query
async def searched(values: QueryItems[int]) -> int:
    return sum(values)


@rest.query
async def maybe_selected(
    values: Annotated[Items[int] | None, Query()] = None,
) -> int:
    return sum(values or [])


@rest.query
async def find(item_id: Nested[int]) -> int:
    return item_id


class Public(Facade):
    submit: Callable[..., Awaitable[int]] = submit
    total: Callable[..., Awaitable[int]] = total
    upload: Callable[..., Awaitable[int]] = upload
    uploads: Callable[..., Awaitable[int]] = uploads
    optional_upload: Callable[..., Awaitable[int]] = optional_upload
    explicit_uploads: Callable[..., Awaitable[int]] = explicit_uploads
    nested_uploads: Callable[..., Awaitable[int]] = nested_uploads
    nested_explicit_uploads: Callable[..., Awaitable[int]] = (
        nested_explicit_uploads
    )
    path: Callable[..., Awaitable[str]] = path
    optional: Callable[..., Awaitable[int]] = optional
    required: Callable[..., Awaitable[int]] = required
    embedded: Callable[..., Awaitable[int]] = embedded
    queried: Callable[..., Awaitable[int]] = queried
    filtered: Callable[..., Awaitable[int]] = filtered
    selected: Callable[..., Awaitable[int]] = selected
    searched: Callable[..., Awaitable[int]] = searched
    maybe_selected: Callable[..., Awaitable[int]] = maybe_selected
    find: Callable[..., Awaitable[int]] = find


def test_generic_aliases_preserve_body_and_path_inputs() -> None:
    api = Rest()
    api.include(Module(Public))
    with TestClient(api.asgi(Boot(api))) as client:
        model = client.post("/api/public/v0/submit", json={"value": 23})
        sequence = client.post("/api/public/v0/total", json=[2, 4])
        file = client.post(
            "/api/public/v0/upload", files={"file": ("a.txt", b"ab")}
        )
        files = client.post(
            "/api/public/v0/uploads", files=[("files", ("a.txt", b"abc"))]
        )
        optional_file = client.post(
            "/api/public/v0/optional-upload", files={"file": ("a.txt", b"abcd")}
        )
        absent_file = client.post("/api/public/v0/optional-upload")
        explicit_files = client.post(
            "/api/public/v0/explicit-uploads",
            files=[("files", ("a.txt", b"abc")), ("files", ("b.txt", b"de"))],
        )
        nested_files = client.post(
            "/api/public/v0/nested-uploads",
            files=[("files", ("a.txt", b"abc"))],
        )
        nested_explicit = client.post(
            "/api/public/v0/nested-explicit-uploads",
            files=[
                ("attachments", ("a.txt", b"ab")),
                ("attachments", ("b.txt", b"cd")),
            ],
        )
        request = client.get("/api/public/v0/path")
        nullable = client.post("/api/public/v0/optional", json={"value": 11})
        required_body = client.post(
            "/api/public/v0/required", json={"value": 12}
        )
        absent = client.post("/api/public/v0/optional")
        wrapped = client.post(
            "/api/public/v0/embedded", json={"data": {"value": 5}}
        )
        query = client.get("/api/public/v0/queried", params={"value": 5})
        filtered_values = client.get(
            "/api/public/v0/filtered", params={"values": [2, 3]}
        )
        invalid_values = client.get(
            "/api/public/v0/filtered", params={"values": [2]}
        )
        selected_values = client.get(
            "/api/public/v0/selected", params={"values": [4, 5]}
        )
        searched_values = client.get(
            "/api/public/v0/searched", params={"values": [3, 5]}
        )
        optional_values = client.get(
            "/api/public/v0/maybe-selected", params={"values": [6, 7]}
        )
        no_values = client.get("/api/public/v0/maybe-selected")
        scalar = client.get("/api/public/v0/find/7")
        paths = client.get("/api/public/v0/openapi.json").json()["paths"]

    assert (model.status_code, model.json()) == (200, 23)
    assert (sequence.status_code, sequence.json()) == (200, 6)
    assert (file.status_code, file.json()) == (200, 2)
    assert (files.status_code, files.json()) == (200, 3)
    assert (optional_file.status_code, optional_file.json()) == (200, 4)
    assert (absent_file.status_code, absent_file.json()) == (200, 0)
    assert (explicit_files.status_code, explicit_files.json()) == (200, 5)
    assert (nested_files.status_code, nested_files.json()) == (200, 3)
    assert (nested_explicit.status_code, nested_explicit.json()) == (200, 4)
    assert (request.status_code, request.json()) == (200, "/api/public/v0/path")
    assert (nullable.status_code, nullable.json()) == (200, 11)
    assert (required_body.status_code, required_body.json()) == (200, 12)
    assert (absent.status_code, absent.json()) == (200, 0)
    assert (wrapped.status_code, wrapped.json()) == (200, 5)
    assert (query.status_code, query.json()) == (200, 5)
    assert (filtered_values.status_code, filtered_values.json()) == (200, 5)
    assert invalid_values.status_code == 422
    assert (selected_values.status_code, selected_values.json()) == (200, 9)
    assert (searched_values.status_code, searched_values.json()) == (200, 8)
    assert (optional_values.status_code, optional_values.json()) == (200, 13)
    assert (no_values.status_code, no_values.json()) == (200, 0)
    assert (
        paths["/filtered"]["get"]["parameters"][0]["schema"]["type"] == "array"
    )
    assert (scalar.status_code, scalar.json()) == (200, 7)
    assert "requestBody" in paths["/submit"]["post"]
    assert "requestBody" in paths["/total"]["post"]
    assert (
        "multipart/form-data"
        in paths["/upload"]["post"]["requestBody"]["content"]
    )
    assert (
        "multipart/form-data"
        in paths["/explicit-uploads"]["post"]["requestBody"]["content"]
    )
    assert paths["/find/{item_id}"]["get"]["parameters"][0]["in"] == "path"


def test_recursive_alias_classification_terminates() -> None:
    assert path_validation.scalar_input(Recursive[int])
    assert (
        path_validation.resolve_input_type(Recursive[int])
        == Recursive[int] | None
    )
