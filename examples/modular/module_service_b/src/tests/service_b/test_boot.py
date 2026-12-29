"""Verify shared activation with the installed provider and two adapters."""

import asyncio

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import Context, Decimal
from fastsprout.testing.core import pytest
from service_a.facade import ServiceAFacade

from service_b.boot import boot
from service_b.facade import InvocationID, QuoteRequestSchema, ServiceBFacade
from tests.service_b.conftest import QuoteInvocationSchema, RunServiceB


async def test_two_adapters_share_modules_but_not_request_context(
    local_provider: type[RunServiceB],
) -> None:
    """Finishing one adapter leaves the shared host active for its peer."""
    both_running = asyncio.Barrier(2)
    first_finished = asyncio.Event()
    invocation_ids: list[InvocationID] = []

    def request_id(call: QuoteInvocationSchema) -> InvocationID:
        return InvocationID(call.label)

    @action
    async def quote(
        call: QuoteInvocationSchema,
        invocation_id: InvocationID = Context(request_id),
    ) -> None:
        await both_running.wait()
        result = await call.facade.prepare_quote(
            QuoteRequestSchema(quantity=3, budget=Decimal("40"))
        )
        assert result.price.total == Decimal("21.75")
        assert (
            result.price.invocation_id is result.invocation_id is invocation_id
        )
        assert invocation_id == call.label
        invocation_ids.append(invocation_id)

    async def check_first(facade: ServiceBFacade) -> None:
        await quote(QuoteInvocationSchema(facade, "first"))
        first_finished.set()

    async def check_second(facade: ServiceBFacade) -> None:
        await quote(QuoteInvocationSchema(facade, "second"))
        await first_finished.wait()
        await asyncio.sleep(0)
        assert second.host.active
        assert first.host.get(ServiceAFacade) is second.host.get(ServiceAFacade)

    first = local_provider(check_first, None)
    second = local_provider(check_second, None)
    second.modules = first.modules

    async with asyncio.timeout(5):
        await Boot(first, second).run()

    assert first.facade is second.facade
    assert sorted(invocation_ids) == ["first", "second"]
    assert not first.host.active
    assert not second.host.active


def test_standalone_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # given
    monkeypatch.setenv("SERVICE_A_UNIT_PRICE", "5.25")
    monkeypatch.setattr(
        "sys.argv",
        ["service-b", "prepare-quote", "--quantity", "3", "--budget", "100"],
    )

    # when
    boot.launch()

    # then
    assert '"total":"15.75"' in capsys.readouterr().out
