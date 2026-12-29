"""Bind gRPC calls to native actions without changing their Python signatures."""

from __future__ import annotations

from collections.abc import (
    AsyncIterable,
    AsyncIterator,
    Iterator,
    Mapping,
    Sequence,
)
from contextlib import aclosing

import grpc as rpc
import grpc.aio as aio
from google.protobuf.descriptor import (
    Descriptor,
    FieldDescriptor,
    MethodDescriptor,
)
from google.protobuf.json_format import ParseDict
from google.protobuf.message import DecodeError, Message
from google.protobuf.message_factory import GetMessageClass
from pydantic_core import to_jsonable_python

from fastsprout.core import FastSproutError, TypeAdapter, ValidationError
from fastsprout.core.types.iterable import resolve_any_iterable
from fastsprout.interfaces.common.implementation.endpoint import Endpoint

from .schema import collection_name

__all__ = ["handler"]


def pack_field(field: FieldDescriptor, value: object) -> object:
    model = field.message_type
    if model is None or not isinstance(value, (dict, list)):
        return value
    if (
        model.containing_type is field.containing_type
        and model.name == collection_name(field.name)
    ):
        return pack(model, {"values": value})
    if model.GetOptions().map_entry and isinstance(value, dict):
        item = model.fields_by_name["value"]
        return {key: pack_field(item, entry) for key, entry in value.items()}
    if isinstance(value, list):
        return [pack(model, item) for item in value]
    return pack(model, value)


def pack(model: Descriptor, value: dict[str, object]) -> dict[str, object]:
    return {
        name: pack_field(model.fields_by_name[name], item)
        for name, item in value.items()
    }


def unpack(value: object) -> object:
    if isinstance(value, Message):
        return {
            field.name: unpack(getattr(value, field.name).values)
            if field.message_type is not None
            and field.message_type.containing_type is field.containing_type
            and field.message_type.name == collection_name(field.name)
            else unpack(getattr(value, field.name))
            for field in value.DESCRIPTOR.fields
            if not field.has_presence or value.HasField(field.name)
        }
    if isinstance(value, Mapping):
        return {key: unpack(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return [unpack(item) for item in value]
    return value


class Call:
    def __init__(
        self, endpoint: Endpoint, method: MethodDescriptor | None
    ) -> None:
        self.endpoint = endpoint
        self.method = method
        self.empty: TypeAdapter[dict[str, object]] = TypeAdapter(
            dict[str, object]
        )

    def decode(self, data: bytes) -> object:
        model = self.endpoint.model
        if self.method is None:
            return (
                model.model_validate_json(data)
                if model
                else self.empty.validate_json(data)
            )
        message = GetMessageClass(self.method.input_type).FromString(data)
        values = unpack(message)
        return model.model_validate(values, by_name=True) if model else values

    def encode(self, result: object) -> bytes:
        if self.method is None:
            return self.endpoint.response.dump_json(result, warnings="error")
        response = GetMessageClass(self.method.output_type)()
        if result is not None:
            values = self.endpoint.response.dump_python(
                result, warnings="error", by_alias=False
            )
            encoded = to_jsonable_python(values, bytes_mode="base64")
            ParseDict(pack(self.method.output_type, encoded), response)
        return response.SerializeToString()

    async def request(
        self, data: bytes, context: aio.ServicerContext[bytes, bytes]
    ) -> object:
        try:
            value = self.decode(data)
        except ValidationError as error:
            await context.abort(
                rpc.StatusCode.INVALID_ARGUMENT, error.errors()[0]["msg"]
            )
        except DecodeError:
            await context.abort(
                rpc.StatusCode.INVALID_ARGUMENT, "Invalid Protobuf message"
            )
        if not self.endpoint.model and value:
            await context.abort(
                rpc.StatusCode.INVALID_ARGUMENT, "Expected an empty object"
            )
        return value

    async def invoke(
        self, data: bytes, context: aio.ServicerContext[bytes, bytes]
    ) -> bytes:
        value = await self.request(data, context)
        try:
            return self.encode(await self.endpoint.execute(value))
        except Exception:
            await context.abort(rpc.StatusCode.INTERNAL, "Action failed")

    async def stream(
        self, data: bytes, context: aio.ServicerContext[bytes, bytes]
    ) -> AsyncIterator[bytes]:
        value = await self.request(data, context)
        try:
            source = await self.endpoint.execute(value)
            if not isinstance(source, (AsyncIterable, Iterator)):
                raise FastSproutError("Expected a gRPC response stream")
            async with aclosing(resolve_any_iterable(source)) as items:
                async for item in items:
                    yield self.encode(item)
        except Exception:
            await context.abort(rpc.StatusCode.INTERNAL, "Action failed")


def handler(
    endpoint: Endpoint, method: MethodDescriptor | None = None
) -> rpc.RpcMethodHandler[bytes, bytes]:
    call = Call(endpoint, method)
    if endpoint.streaming:
        return rpc.unary_stream_rpc_method_handler(call.stream)
    return rpc.unary_unary_rpc_method_handler(call.invoke)
