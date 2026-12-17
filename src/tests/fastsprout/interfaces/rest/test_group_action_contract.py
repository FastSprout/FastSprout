from collections.abc import AsyncIterator
from typing import Annotated

import pytest

from fastsprout.actions import Action, action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


def test_rest_group_rejects_scalar_action_input() -> None:
    with pytest.raises(FastSproutError, match=r"PricesService\.calculate"):

        @rest
        class PricesService:
            @action
            async def calculate(self, quantity: int) -> int:
                return quantity * 12


def test_rest_group_rejects_invalid_result() -> None:
    with pytest.raises(FastSproutError, match=r"PricesService\.calculate"):

        @rest
        class PricesService:
            @action
            async def calculate(self, request: PriceRequestSchema) -> int:
                return request.quantity * 12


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


def test_rest_group_rejects_multiple_schema_inputs() -> None:
    with pytest.raises(FastSproutError, match="at most one Schema input"):

        @rest
        class PricesService:
            @action
            async def calculate(
                self, first: PriceRequestSchema, second: PriceRequestSchema
            ) -> PriceSchema:
                return PriceSchema(amount=first.quantity + second.quantity)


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
@pytest.mark.parametrize("valid", [False, True])
async def test_rest_checks_resolved_alias(
    monkeypatch: pytest.MonkeyPatch,
    method_kind: str,
    stream: bool,
    valid: bool,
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
        + ("LaterSchema = PriceSchema\n" if valid else "LaterSchema = int\n"),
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
    if valid:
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
    else:
        with pytest.raises(
            FastSproutError, match=r"PricesService\.calculate.*request"
        ):
            async with TestRest(api.asgi(Boot(api))):
                pass


async def test_rest_rejects_unresolved_action_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace = {"rest": rest, "PriceSchema": PriceSchema}
    exec(
        "type FuturePrice = Missing\n"
        "@rest\n"
        "class PricesService:\n"
        "    async def calculate(self, request: FuturePrice) -> PriceSchema:\n"
        "        return PriceSchema(amount=1)\n",
        namespace,
    )
    facade = type(
        "Catalog",
        (Facade,),
        {"__annotations__": {"prices": namespace["PricesService"]}},
    )
    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0",
    )
    api = Rest()
    api.include(Module(facade))
    with pytest.raises(
        FastSproutError, match=r"PricesService\.calculate.*request"
    ):
        async with TestRest(api.asgi(Boot(api))):
            pass


def test_rest_group_checks_known_input_with_unresolved_result() -> None:
    with pytest.raises(FastSproutError, match=r"PricesService\.calculate"):

        @rest
        class PricesService:
            @action
            async def calculate(self, quantity: "int") -> "LaterSchema":
                return LaterSchema(amount=quantity)

    class LaterSchema(BaseSchema):
        amount: int


@pytest.mark.parametrize("input_hint", ["PriceRequestSchema", "MissingSchema"])
def test_rest_group_reports_invalid_annotation_as_fastsprout_error(
    input_hint: str,
) -> None:
    async def calculate(self, request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity)

    calculate.__annotations__ = {"request": input_hint, "return": "int | 1"}
    group = type("PricesService", (), {"calculate": action(calculate)})
    with pytest.raises(FastSproutError, match=r"PricesService\.calculate"):
        rest(group)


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


def test_rest_group_rejects_generic_alias_to_non_schema() -> None:
    with pytest.raises(
        FastSproutError, match=r"PricesService\.calculate.*request"
    ):

        @rest
        class PricesService:
            @action
            async def calculate(self, request: Identity[int]) -> PriceSchema:
                return PriceSchema(amount=request)


def test_rest_group_rejects_generic_alias_to_invalid_result() -> None:
    with pytest.raises(
        FastSproutError, match=r"PricesService\.calculate.*result"
    ):

        @rest
        class PricesService:
            @action
            async def calculate(self) -> ResultList[int]:
                return [1]


def test_rest_group_rejects_inherited_invalid_method() -> None:
    class BaseService:
        async def calculate(self, quantity: int) -> PriceSchema:
            return PriceSchema(amount=quantity)

    with pytest.raises(FastSproutError, match=r"PricesService\.calculate"):

        @rest
        class PricesService(BaseService):
            pass


def test_rest_group_rejects_invalid_static_method() -> None:
    with pytest.raises(FastSproutError, match=r"PricesService\.calculate"):

        @rest
        class PricesService:
            # The undecorated method is the invalid declaration under test.
            @staticmethod
            # pylint: disable=missing-action-decorator
            async def calculate(quantity: int) -> PriceSchema:
                return PriceSchema(amount=quantity)


def test_action_class_is_not_inspected_as_group() -> None:
    @rest.post("/price")
    class Calculate(Action[PriceRequestSchema, PriceSchema]):
        async def __call__(self, request: PriceRequestSchema) -> PriceSchema:
            return PriceSchema(amount=request.quantity)

        def helper(self, value: int) -> int:
            return value
