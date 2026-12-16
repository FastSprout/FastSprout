"""REST exposes actions wrapping callable instances."""

from collections.abc import Awaitable, Callable
from functools import wraps

import pytest

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


async def test_rest_exposes_wrapped_callable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Calculator:
        async def __call__(self, value: int) -> int:
            return value * 2

    calculator = Calculator()

    @rest.query
    @wraps(calculator)
    async def calculate(value: int) -> int:
        return await calculator(value)

    class Catalog(Facade):
        price: Callable[[int], Awaitable[int]] = calculate

    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0",
    )
    api = Rest()
    api.include(Module(Catalog))

    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v1/price/6")

    assert response.status_code == 200
    assert response.json() == 12
