"""Verify independent Boot activation lifetimes."""

import asyncio
from importlib import import_module
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.modular import Facadeable, Module

from .test_runtime import Adapter, Declaration


@pytest.mark.asyncio
async def test_independent_hosts_and_restarts_have_separate_activations(
    installed_modules: Path,
) -> None:
    # given
    example = import_module("example_b")
    barrier = asyncio.Barrier(4)

    class TrackingAdapter(Adapter):
        def __init__(self, module: Declaration) -> None:
            super().__init__(module)
            self.facades: list[Facadeable] = []

        async def __call__(self, host: Hostable) -> None:
            public = host.get(example.Public)
            self.facades.append(public)
            self.values.append(public.result)
            await barrier.wait()

    first = Module(
        example.Public,
        example.Settings(suffix="1"),
        configure=example.configure,
    )
    second = Module(
        example.Public,
        example.Settings(suffix="2"),
        configure=example.configure,
    )
    a, b = TrackingAdapter(first), TrackingAdapter(first)
    c, d = TrackingAdapter(second), TrackingAdapter(second)
    hosts = (Boot(a, b), Boot(c, d))

    # when
    for _ in range(2):
        await asyncio.gather(*(host.run() for host in hosts))

    # then
    assert a.values == b.values == ["A1", "A1"]
    assert c.values == d.values == ["A2", "A2"]
    for index in range(2):
        assert a.facades[index] is b.facades[index]
        assert c.facades[index] is d.facades[index]
    assert (
        len({id(facade) for adapter in (a, c) for facade in adapter.facades})
        == 4
    )
    events = import_module("example_a").events
    assert events == (["open", "init"] * 2 + ["close"] * 2) * 2
