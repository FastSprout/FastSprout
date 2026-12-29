"""Derive a versioned Protobuf service from the selected module actions."""

import re
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from enum import IntEnum
from typing import get_args, get_origin
from uuid import UUID
from zlib import crc32

from pydantic import BaseModel
from pydantic.alias_generators import to_pascal

from fastsprout.actions.service.datas import Page
from fastsprout.core import FastSproutError
from fastsprout.interfaces.common.implementation.endpoint import Endpoint
from fastsprout.interfaces.common.implementation.inputs import option_type

from .. import RPC, ProtoField

__all__ = ["Contract", "collection_name", "contracts"]


def collection_name(field: str) -> str:
    return f"FastSproutCollection_{field}"


def identifier(name: str) -> str:
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", name):
        raise FastSproutError(f"Invalid Protobuf identifier: {name!r}")
    return name


def field_number(name: str) -> int:
    # Field numbers are local to a message. Skip the range reserved by protoc.
    return 20000 + crc32(name.encode()) % (2**29 - 20000)


def schema_model(model: object) -> type[BaseModel] | None:
    if model is None or model is type(None):
        return None
    if isinstance(model, type) and issubclass(model, BaseModel):
        return model
    raise FastSproutError(f"Expected a Protobuf schema, got {model!r}")


def message_name(model: type[BaseModel]) -> str:
    if issubclass(model, Page) and model.__name__.startswith("Page["):
        return identifier(model.__name__[5:-1] + "Page")
    return identifier(getattr(model, "__proto_name__", model.__name__))


class Contract:
    def __init__(self, package: str) -> None:
        self.package = package
        self.services: dict[str, dict[str, Endpoint]] = {}
        self.models: dict[str, type[BaseModel] | None] = {}
        self.enums: dict[str, type[IntEnum]] = {}
        self.messages: dict[str, list[str]] = {}

    def add(self, endpoint: Endpoint, rpc: RPC | None = None) -> None:
        action = endpoint.action
        group = "".join(part.name for part in action.groups)
        service = identifier(
            rpc.service
            if rpc
            else group or to_pascal(self.package.split(".")[0]) + "Service"
        )
        method = identifier(rpc.method if rpc else to_pascal(action.name))
        methods = self.services.setdefault(service, {})
        if method in methods:
            raise FastSproutError(
                f"Duplicate RPC {self.package}.{service}/{method}"
            )
        methods[method] = endpoint

    def message(self, model: object) -> str:
        model = schema_model(model)
        name = message_name(model) if model else "Empty"
        if self.models.setdefault(name, model) is not model:
            raise FastSproutError(f"Conflicting Protobuf message {name}")
        if name in self.messages:
            return name
        self.messages[name] = []
        if model:
            self.fields(name, model)
        return name

    def fields(self, message: str, model: type[BaseModel]) -> None:
        numbers: set[int] = set()
        for name, field in sorted(model.model_fields.items()):
            original = next(
                (
                    meta
                    for meta in field.metadata
                    if isinstance(meta, ProtoField)
                ),
                None,
            )
            number = original.number if original else field_number(name)
            if number in numbers:
                raise FastSproutError(
                    f"Protobuf field number collision in {message}: {name}"
                )
            numbers.add(number)
            if original:
                self.collect_types(option_type(field.annotation))
                kind = original.wire
            else:
                kind = self.field_type(option_type(field.annotation))
                if not field.is_required() and kind.startswith(
                    ("map<", "repeated ")
                ):
                    wrapper = collection_name(name)
                    self.messages[message].append(
                        f"  message {wrapper} {{ {kind} values = 1; }}"
                    )
                    kind = wrapper
            self.messages[message].append(
                f"  {kind} {identifier(name)} = {number};"
            )

    def collect_types(self, annotation: object) -> None:
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            self.message(annotation)
        elif isinstance(annotation, type) and issubclass(annotation, IntEnum):
            self.enums[annotation.__name__] = annotation
        else:
            for item in get_args(annotation):
                self.collect_types(item)

    def field_type(self, annotation: object) -> str:
        if get_origin(annotation) in (list, Sequence, set):
            (item,) = get_args(annotation)
            return "repeated " + self.scalar(item)
        if get_origin(annotation) is dict:
            key, value = get_args(annotation)
            if key is not str:
                raise FastSproutError("Protobuf maps require string keys")
            return f"map<string, {self.scalar(value)}>"
        return "optional " + self.scalar(annotation)

    def scalar(self, annotation: object) -> str:
        if annotation in (str, date, datetime, UUID, Decimal):
            return "string"
        scalars: dict[object, str] = {
            int: "int64",
            float: "double",
            bool: "bool",
            bytes: "bytes",
        }
        return scalars.get(annotation) or self.message(annotation)

    def source(self) -> str:
        services = []
        for name, methods in sorted(self.services.items()):
            services.append(f"service {name} {{")
            for method, endpoint in sorted(methods.items()):
                request = self.message(endpoint.model)
                result = self.message(endpoint.output)
                stream = "stream " if endpoint.streaming else ""
                services.append(
                    f"  rpc {method}({request}) returns ({stream}{result});"
                )
            services.extend(["}", ""])
        lines = [
            'syntax = "proto3";',
            "",
            f"package {self.package};" if self.package else "",
            "",
        ]
        for name, enum in sorted(self.enums.items()):
            lines.append(f"enum {name} {{")
            lines.extend(f"  {item.name} = {item.value};" for item in enum)
            lines.extend(["}", ""])
        for name, fields in sorted(self.messages.items()):
            lines.extend([f"message {name} {{", *fields, "}", ""])
        return "\n".join(lines + services)


def contracts(selected: tuple[Endpoint, ...]) -> dict[str, Contract]:
    result: dict[str, Contract] = {}
    for endpoint in selected:
        action = endpoint.action
        rpc = next(
            (item for item in action.bindings if isinstance(item, RPC)), None
        )
        package = (
            rpc_package(endpoint)
            if rpc is None
            else ".".join(identifier(part) for part in rpc.package.split("."))
            if rpc.package
            else ""
        )
        if package not in result:
            result[package] = Contract(package)
        result[package].add(endpoint, rpc)
    return result


def rpc_package(endpoint: Endpoint) -> str:
    action = endpoint.action
    major = action.read_module_major() if action.read_module_major else None
    name = endpoint.path[0].replace("-", "_")
    if name[:1].isdigit():
        name = "_" + name
    return f"{identifier(name)}.v{major or 0}"
