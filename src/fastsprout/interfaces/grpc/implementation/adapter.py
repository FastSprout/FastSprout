"""Serve versioned Protobuf services and the original JSON methods."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import grpc as rpc
import grpc.aio as aio
from google.protobuf.descriptor_pool import DescriptorPool
from grpc_reflection.v1alpha import reflection

from fastsprout.core import FastSproutError
from fastsprout.interfaces.common import BoundAction
from fastsprout.interfaces.common.implementation.endpoint import (
    Endpoint,
    endpoints,
)

from .. import grpc
from .compiler import compile_contract, generate, write_source
from .schema import Contract, contracts
from .transport import handler

__all__ = ["GRPC", "descriptors"]


def descriptors(packages: dict[str, Contract]) -> DescriptorPool:
    pool = DescriptorPool()
    with TemporaryDirectory() as work:
        for contract in packages.values():
            pool.Add(compile_contract(write_source(Path(work), contract)))
    return pool


def register(
    server: aio.Server,
    selected: tuple[Endpoint, ...],
    packages: dict[str, Contract],
    pool: DescriptorPool,
) -> None:
    services: dict[str, dict[str, rpc.RpcMethodHandler[bytes, bytes]]] = {}
    for endpoint in selected:
        service = ".".join(endpoint.path[:-1]).replace("-", "_")
        method = endpoint.path[-1].replace("-", "_")
        services.setdefault(service, {})[method] = handler(endpoint)
    names = [reflection.SERVICE_NAME]
    for contract in packages.values():
        for name, methods in contract.services.items():
            full = f"{contract.package}.{name}" if contract.package else name
            names.append(full)
            descriptor = pool.FindServiceByName(full)
            services[full] = {
                key: handler(endpoint, descriptor.methods_by_name[key])
                for key, endpoint in methods.items()
            }
    server.add_generic_rpc_handlers(
        tuple(
            rpc.method_handlers_generic_handler(name, methods)
            for name, methods in services.items()
        )
    )
    reflection.enable_server_reflection(names, server, pool=pool)


class GRPC:
    """Listen on a separate TCP port for @grpc actions."""

    def __init__(self, *, host: str = "127.0.0.1", port: int = 50051) -> None:
        self.host = host
        self.port = port

    def generate_grpc(
        self, actions: tuple[BoundAction, ...], output: Path, *, check: bool
    ) -> None:
        selected = tuple(endpoints(actions, grpc, "grpc", streams=True))
        generate(contracts(selected), output, check=check)

    @asynccontextmanager
    async def listen(
        self, actions: tuple[BoundAction, ...]
    ) -> AsyncIterator[None]:
        selected = tuple(endpoints(actions, grpc, "grpc", streams=True))
        packages = contracts(selected)
        pool = await asyncio.to_thread(descriptors, packages)
        server = aio.server(options=(("grpc.so_reuseport", 0),))
        address = f"{self.host}:{self.port}"
        try:
            register(server, selected, packages, pool)
            try:
                server.add_insecure_port(address)
                await server.start()
            except RuntimeError as error:
                raise FastSproutError(
                    f"Cannot start gRPC at {address}"
                ) from error
            yield
        finally:
            await server.stop(grace=5)
