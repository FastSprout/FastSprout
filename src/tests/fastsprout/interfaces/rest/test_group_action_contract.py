from collections.abc import AsyncIterator
from typing import Annotated

import pytest

from fastsprout.actions import Action, action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class PriceRequestSchema(BaseSchema):
    quantity: int


class PriceSchema(BaseSchema):
    amount: int


def test_rest_group_accepts_annotated_input_and_nullable_result() -> None:
    @rest
    class PricesService:
        @action
        async def calculate(
            self, request: Annotated[PriceRequestSchema, "price request"]
        ) -> PriceSchema | None:
            return (
                PriceSchema(amount=request.quantity)
                if request.quantity
                else None
            )


type PriceRequest = PriceRequestSchema
type Price = PriceSchema
type ResultList[T] = list[T]
type Identity[T] = T


def test_rest_group_accepts_alias_to_later_schema() -> None:
    exec(
        "type FuturePrice = FuturePriceSchema\n"
        "@rest\n"
        "class PricesService:\n"
        "    async def calculate(self, request: FuturePrice) -> PriceSchema:\n"
        "        return PriceSchema(amount=request.amount)\n"
        "class FuturePriceSchema(BaseSchema):\n"
        "    amount: int\n",
        {"rest": rest, "BaseSchema": BaseSchema, "PriceSchema": PriceSchema},
    )


@pytest.mark.parametrize("method_kind", ["instance", "static", "class"])
@pytest.mark.parametrize("stream", [False, True])
async def test_rest_checks_resolved_alias(
    monkeypatch: pytest.MonkeyPatch,
    method_kind: str,
    stream: bool,
) -> None:
    namespace = {
        "rest": rest,
        "PriceSchema": PriceSchema,
        "AsyncIterator": AsyncIterator,
    }
    decorator = {
        "instance": "",
        "static": "    @staticmethod\n",
        "class": "    @classmethod\n",
    }[method_kind]
    receiver = {"instance": "self, ", "static": "", "class": "cls, "}[
        method_kind
    ]
    result = "AsyncIterator[PriceSchema]" if stream else "PriceSchema"
    statement = "yield" if stream else "return"
    exec(
        "type FuturePrice = LaterSchema\n"
        "@rest\n"
        "class PricesService:\n"
        + decorator
        + "    async def calculate("
        + receiver
        + f"request: FuturePrice) -> {result}:\n"
        + f"        {statement} PriceSchema(amount=request.amount)\n"
        + "LaterSchema = PriceSchema\n",
        namespace,
    )
    service = namespace["PricesService"]
    facade = type(
        "Catalog", (Facade,), {"__annotations__": {"prices": service}}
    )
    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0",
    )
    api = Rest()
    api.include(Module(facade))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/catalog/v1/prices", json={"amount": 3}
        )
        invalid = await client.post(
            "/api/catalog/v1/prices", json={"amount": "invalid"}
        )
    assert response.status_code == 200
    assert response.json() == {"amount": 3}
    assert invalid.status_code == 422


async def test_rest_group_accepts_schema_and_dependencies() -> None:
    @rest
    class PricesService:
        @action
        async def calculate(
            self, request: PriceRequestSchema, factor: int = Depends()
        ) -> PriceSchema:
            return PriceSchema(amount=request.quantity * factor)

    assert (
        await PricesService().calculate(PriceRequestSchema(quantity=2), 3)
    ).amount == 6


async def test_assigned_actions_keep_their_explicit_routes() -> None:
    # given
    @rest.get("/direct-price")
    async def direct_price() -> PriceSchema:
        return PriceSchema(amount=1)

    @rest.get("/service-price")
    async def service_price() -> PriceSchema:
        return PriceSchema(amount=2)

    @rest
    class PricesService:
        price = service_price

    class Catalog(Facade):
        direct = direct_price
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        direct = await client.get("/api/catalog/v0/direct-price")
        nested = await client.get("/api/catalog/v0/service-price")

    # then
    assert direct.json() == {"amount": 1}
    assert nested.json() == {"amount": 2}


def test_rest_group_accepts_schema_aliases() -> None:
    @rest
    class PricesService:
        @action
        async def calculate(self, request: PriceRequest) -> Price:
            return PriceSchema(amount=request.quantity)


def test_rest_group_accepts_generic_schema_aliases() -> None:
    @rest
    class PricesService:
        @action
        async def calculate(
            self, request: Identity[PriceRequestSchema]
        ) -> ResultList[PriceSchema]:
            return [PriceSchema(amount=request.quantity)]


def test_action_class_is_not_inspected_as_group() -> None:
    @rest.post("/price")
    class Calculate(Action[PriceRequestSchema, PriceSchema]):
        async def __call__(self, request: PriceRequestSchema) -> PriceSchema:
            return PriceSchema(amount=request.quantity)

        def helper(self, value: int) -> int:
            return value
