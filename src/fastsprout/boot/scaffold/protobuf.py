"""Render service methods from the RPCs in a compiled proto3 contract."""

from keyword import iskeyword
from pathlib import Path
from textwrap import indent

from pydantic.alias_generators import to_snake

import fastsprout.interfaces.grpc as grpc_interface
from fastsprout.core import FastSproutError

from .service import ServiceSource

__all__ = ["protobuf_service"]


def protobuf_service(source: Path) -> ServiceSource:
    try:
        schemas, methods = grpc_interface.generate_service(source)
    except ModuleNotFoundError as error:
        raise FastSproutError(
            "Install fastsprout[grpc] to import Protobuf"
        ) from error
    return render_service(schemas, methods)


def render_service(
    schemas: str, methods: list[grpc_interface.ProtoMethod]
) -> ServiceSource:
    services: dict[str, dict[str, str]] = {}
    tests = []
    owners: dict[str, str] = {}
    for rpc in methods:
        name = rpc.service.removesuffix("Service") + "Service"
        if (
            name.startswith("_")
            or owners.setdefault(name, rpc.service) != rpc.service
        ):
            raise FastSproutError(f"Duplicate service name {name}")
        actions = services.setdefault(name, {})
        method = to_snake(rpc.method)
        if (
            method in actions
            or method.startswith("_")
            or iskeyword(method)
            or not method.isidentifier()
        ):
            raise FastSproutError(
                f"Invalid or duplicate RPC method {name}.{method}"
            )
        result = f"schemas.{rpc.response}"
        if rpc.streaming:
            result = f"typing.AsyncIterator[{result}]"
        actions[method] = (
            f"@grpc.method({rpc.package!r}, {rpc.service!r}, {rpc.method!r})\n"
            f"async def {method}(self, request: schemas.{rpc.request}) -> {result}:\n"
            f"    raise FastSproutError('Not implemented: {rpc.method}')"
        )
        tests.append(
            f"    with raises(FastSproutError, match='Not implemented'):\n"
            f"        await {name}().{method}(schemas.{rpc.request}())"
        )
    classes = [
        f"@all_in\nclass {name}:\n"
        + indent("\n\n".join(actions.values()), "    ")
        for name, actions in services.items()
    ]
    return ServiceSource(
        "grpc",
        schemas,
        f"""import typing
from fastsprout.core import FastSproutError
from fastsprout.interfaces.common import all_in
from fastsprout.interfaces.grpc import grpc
from ..contracts import schemas

__all__ = {list(services)!r}
{"\n\n".join(classes)}
""",
        f"""from pytest import raises
from fastsprout.core import FastSproutError
from {{package}}.actions.service import {", ".join(services)}
from {{package}}.contracts import schemas

async def test_unimplemented_operations() -> None:
{"\n".join(tests)}
""",
    )
