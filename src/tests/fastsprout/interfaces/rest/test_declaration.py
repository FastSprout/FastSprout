"""REST metadata on native actions and groups."""

import subprocess
import sys
from http import HTTPMethod
from pathlib import Path

import pytest

from fastsprout.actions import action
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.common import BoundAction, Operation, bindings
from fastsprout.interfaces.common.implementation.contract import action_contract
from fastsprout.interfaces.rest import rest
from fastsprout.interfaces.rest.declaration import RouteBinding
from tests.type_checking import TypeChecker


def test_rest_declarations_work_without_fastapi() -> None:
    code = (
        "import sys\n"
        "sys.modules['fastapi'] = None\n"
        "from fastsprout.interfaces.rest import rest\n"
        "async def ping() -> None:\n"
        "    pass\n"
        "assert callable(rest.query(ping))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, check=False
    )
    assert result.returncode == 0, result.stderr.decode()


class PriceRequestSchema(BaseSchema):
    quantity: int


class PriceSchema(BaseSchema):
    amount: int


def test_rest_group_rejects_missing_action_result_annotation() -> None:
    async def calculate(self, request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity)

    calculate.__annotations__.pop("return")
    group = type("PricesService", (), {"calculate": action(calculate)})
    with pytest.raises(
        FastSproutError, match=r"PricesService\.calculate.*result"
    ):
        rest(group)


async def test_rest_query_keeps_native_action_and_http_metadata() -> None:
    @rest.get("/prices", status_code="HTTP_200_OK")
    @rest.query
    async def price(request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)

    declarations = tuple(bindings(price))
    contract = action_contract(BoundAction(price, "price", (), declarations))
    route = next(
        item
        for item in declarations
        if isinstance(item, RouteBinding) and item.method is HTTPMethod.GET
    )

    assert (await price(PriceRequestSchema(quantity=3))).amount == 36
    assert contract.operation is Operation.QUERY
    assert route.path == "/prices"
    assert route.status_code == "HTTP_200_OK"


async def test_rest_group_declaration_and_action_override() -> None:
    @rest
    class PricesService:
        @rest.query
        async def calculate(self, request: PriceRequestSchema) -> PriceSchema:
            return PriceSchema(amount=request.quantity * 12)

    result = await PricesService().calculate(PriceRequestSchema(quantity=3))
    assert result.amount == 36
    assert any(
        isinstance(item, RouteBinding) for item in bindings(PricesService)
    )
    assert (
        action_contract(
            BoundAction(
                PricesService().calculate,
                "calculate",
                (),
                tuple(bindings(PricesService.calculate)),
            )
        ).operation
        is Operation.QUERY
    )


def test_rest_uses_dependencies_declared_on_an_existing_action_group() -> None:
    def authenticate() -> None:
        pass

    @rest
    @action
    class ProtectedService:
        authorization: None = Depends(authenticate)

        @rest.query
        async def price(self) -> PriceSchema:
            return PriceSchema(amount=12)

    route = next(
        entry
        for entry in bindings(ProtectedService)
        if isinstance(entry, RouteBinding)
    )
    dependencies = route.route_options.get("dependencies")
    assert dependencies is not None
    assert [item.dependency for item in dependencies] == [authenticate]


def test_rest_options_can_be_refined_without_mutating_the_original() -> None:
    template = rest.get("/items", status_code="HTTP_200_OK", tags=["items"])
    custom = template(status_code=None, response_class=None, summary="List")

    assert template.status_code == "HTTP_200_OK"
    assert "summary" not in template.route_options
    assert custom.status_code is None and custom.response_class is None
    assert custom.route_options == {"tags": ["items"], "summary": "List"}


def test_websocket_rejects_http_only_options() -> None:
    binding = rest.websocket("/chat", name="chat")
    assert binding.path == "/chat" and binding.is_websocket
    with pytest.raises(
        FastSproutError, match="response_class, status_code, summary"
    ):
        RouteBinding(
            websocket=True,
            status_code=None,
            response_class=None,
            summary="Chat",
        )


def test_action_contract_typing(type_checker: TypeChecker) -> None:
    type_checker.check(
        Path(__file__).with_name("action_contract_typing.py.txt")
    )
