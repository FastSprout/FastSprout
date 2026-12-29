"""Generate a client, then call a live server without loading generated code into Boot."""

import asyncio
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.boot.implementation.grpc import generate_grpc
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.grpc import GRPC, grpc
from fastsprout.modular import Module


class CountSchema(BaseSchema):
    count: int


class BatchSchema(BaseSchema):
    title: str
    payload: bytes
    counts: list[CountSchema]
    flags: dict[str, bool]
    summary: CountSchema | None = None
    tags: list[str] | None = None
    labels: dict[str, str] | None = None


@grpc
async def echo(request: BatchSchema) -> BatchSchema:
    return request


@grpc
async def supplied(request: BatchSchema) -> CountSchema:
    return CountSchema(count=len(request.model_fields_set & {"tags", "labels"}))


@grpc
class PricesService:
    @action
    async def quote(self, request: CountSchema) -> CountSchema:
        return CountSchema(count=request.count * 2)

    @grpc
    async def watch(self, request: CountSchema) -> AsyncIterator[CountSchema]:
        for value in range(request.count):
            yield CountSchema(count=value)


@grpc
def numbers() -> Iterator[CountSchema]:
    yield CountSchema(count=3)


@grpc
async def clear() -> None:
    pass


def application(port: int) -> Boot:
    return Boot(
        Network(GRPC(port=port)), modules=(Module.from_namespace(__name__),)
    )


CLIENT = """
import sys
import grpc
from grpc_reflection.v1alpha.proto_reflection_descriptor_database import ProtoReflectionDescriptorDatabase
import test_generation_v0_pb2 as models
from test_generation_v0_pb2_grpc import PricesServiceStub, TestGenerationServiceStub

with grpc.insecure_channel(sys.argv[1]) as channel:
    grpc.channel_ready_future(channel).result(timeout=8)
    db = ProtoReflectionDescriptorDatabase(channel)
    name = 'test_generation.v0.PricesService'
    assert name in db.get_services()
    assert db.FindFileContainingSymbol(name).package == 'test_generation.v0'
    client = PricesServiceStub(channel)
    request = models.CountSchema(count=3)
    assert client.Quote(request, timeout=3).count == 6
    assert [row.count for row in client.Watch(request,timeout=3)] == [0,1,2]
    other = TestGenerationServiceStub(channel)
    assert [row.count for row in other.Numbers(models.Empty(),timeout=3)] == [3]
    assert other.Clear(models.Empty(),timeout=3) == models.Empty()
    batch = models.BatchSchema(title="box",payload=bytes([0,255]),counts=[request],flags={"x":True})
    assert other.Echo(batch,timeout=3) == batch
    assert other.Supplied(batch,timeout=3).count == 0
    batch.summary.CopyFrom(request)
    batch.tags.SetInParent()
    batch.labels.SetInParent()
    assert other.Supplied(batch,timeout=3).count == 2
    assert other.Echo(batch,timeout=3) == batch
    batch.tags.values.append("red")
    batch.labels.values["size"] = "small"
    assert other.Echo(batch,timeout=3) == batch
    for data in (b"", bytes([255])):
        try:
            channel.unary_unary("/test_generation.v0.PricesService/Quote")(data,timeout=3)
        except grpc.RpcError as error:
            assert error.code() == grpc.StatusCode.INVALID_ARGUMENT
        else:
            raise AssertionError("Invalid request accepted")
"""


async def test_generated_client(tmp_path: Path, unused_tcp_port: int) -> None:
    boot = application(unused_tcp_port)
    await generate_grpc(boot, tmp_path, check=False)
    assert (tmp_path / "test_generation_v0_pb2.pyi").is_file()
    assert (tmp_path / "test_generation_v0_pb2_grpc.pyi").is_file()
    task = asyncio.create_task(boot.run())
    try:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            CLIENT,
            f"127.0.0.1:{unused_tcp_port}",
            cwd=tmp_path,
        )
        assert await process.wait() == 0
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


async def test_lint(tmp_path: Path) -> None:
    boot = application(50051)
    with pytest.raises(FastSproutError, match="Missing reference"):
        await generate_grpc(boot, tmp_path, check=True)
    await generate_grpc(boot, tmp_path, check=False)
    await generate_grpc(boot, tmp_path, check=True)
    source = tmp_path / "test_generation_v0.proto"
    removed = tmp_path / "old.proto"
    removed.write_text('syntax="proto3"; package old; message Old {}')
    with pytest.raises(FastSproutError, match=r"old\.proto"):
        await generate_grpc(boot, tmp_path, check=True)
    removed.unlink()
    original = source.read_text()
    source.write_text(
        original.replace("map<string, bool>", "map<string, string>")
    )
    with pytest.raises(FastSproutError, match="FlagsEntry"):
        await generate_grpc(boot, tmp_path, check=True)
    changed = original.replace("int64 count", "string count")
    source.write_text(changed)
    for check in (True, False):
        with pytest.raises(FastSproutError, match=r"CountSchema\.count"):
            await generate_grpc(boot, tmp_path, check=check)
        assert source.read_text() == changed
