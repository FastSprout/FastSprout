"""Call a native gRPC listener through a real channel."""

import asyncio
from collections.abc import Iterator
from unittest.mock import patch

import grpc as rpc
import pytest

import fastsprout.interfaces.grpc as grpc_package
from fastsprout.boot import Boot
from fastsprout.boot.server import worker_group
from fastsprout.core import BaseSchema, Depends, FastSproutError, PositiveInt
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.grpc import GRPC, grpc
from fastsprout.modular import BaseSettings, Module


class PricingSettings(BaseSettings):
    rate: int


class OrderSchema(BaseSchema):
    quantity: PositiveInt


class PriceSchema(BaseSchema):
    total: int


@grpc
async def quote(
    request: OrderSchema, settings: PricingSettings = Depends()
) -> PriceSchema:
    if request.quantity == 9:
        raise FastSproutError("private details")
    return PriceSchema(total=request.quantity * settings.rate)


@grpc
async def stock() -> PriceSchema:
    return PriceSchema(total=1)


@grpc
def prices() -> Iterator[PriceSchema]:
    yield PriceSchema(total=1)


async def test_native(unused_tcp_port: int) -> None:
    assert not hasattr(grpc_package, "unknown")
    ready = asyncio.Event()
    network = Network(GRPC(port=unused_tcp_port), before_start=ready.set)
    boot = Boot(
        network,
        modules=(Module.from_namespace(__name__, PricingSettings(rate=5)),),
    )
    assert worker_group(boot) is None
    address = f"127.0.0.1:{unused_tcp_port}"
    task = asyncio.create_task(boot.run())
    try:
        await asyncio.wait_for(ready.wait(), timeout=3)
        async with rpc.aio.insecure_channel(address) as channel:
            call: rpc.aio.UnaryUnaryMultiCallable[bytes, bytes] = (
                channel.unary_unary("/test_catalog/quote")
            )
            assert (
                await call(b'{"quantity":2}', wait_for_ready=True, timeout=4)
                == b'{"total":10}'
            )
            stock_call: rpc.aio.UnaryUnaryMultiCallable[bytes, bytes] = (
                channel.unary_unary("/test_catalog/stock")
            )
            assert await stock_call(b"{}") == b'{"total":1}'
            for method, data, status in (
                (call, b"{}", rpc.StatusCode.INVALID_ARGUMENT),
                (stock_call, b'{"n":1}', rpc.StatusCode.INVALID_ARGUMENT),
                (call, b'{"quantity":9}', rpc.StatusCode.INTERNAL),
            ):
                with pytest.raises(rpc.aio.AioRpcError) as error:
                    await method(data)
                assert error.value.code() == status
                assert "private details" not in str(error.value)
            stream: rpc.aio.UnaryStreamMultiCallable[bytes, bytes] = (
                channel.unary_stream("/test_catalog/prices")
            )
            with patch(
                "fastsprout.interfaces.common.implementation.endpoint.Endpoint.execute",
                return_value=42,
            ):
                with pytest.raises(rpc.aio.AioRpcError) as invalid:
                    await stream(b"{}").read()
                assert invalid.value.code() == rpc.StatusCode.INTERNAL
            with pytest.raises(FastSproutError, match="Cannot start"):
                async with GRPC(port=unused_tcp_port).listen(()):
                    pytest.fail("port already in use")
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    async with GRPC(port=unused_tcp_port).listen(()):
        pass
