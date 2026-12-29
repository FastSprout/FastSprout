"""Quote acceptance uses the installed pricing module and its own budget limit."""

import asyncio
import sys
from pathlib import Path
from typing import AsyncGenerator

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import Context, Decimal, FastSproutError, inject_depends
from fastsprout.testing.core import pytest
from service_a.facade import PriceRequestSchema, ServiceAFacade

from service_b.facade import (
    InvocationID,
    QuotePreparedEvent,
    QuoteRejected,
    QuoteRejectionReason,
    QuoteRequestSchema,
    ServiceBFacade,
    ServiceBSettings,
)
from tests.service_b.conftest import QuoteInvocationSchema, RunServiceB


async def test_quote_has_own_settings_and_context(
    local_provider: type[RunServiceB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setenv("SERVICE_B_MAX_TOTAL", "invalid")
    closed: list[InvocationID] = []
    failures: list[QuoteRejected] = []
    request_open = asyncio.Event()
    rejecting_host_closed = asyncio.Event()

    async def request_scope(
        call: QuoteInvocationSchema,
    ) -> AsyncGenerator[InvocationID, None]:
        invocation_id = InvocationID(call.label)
        try:
            yield invocation_id
        except QuoteRejected as error:
            failures.append(error)
            raise
        finally:
            closed.append(invocation_id)

    @action
    async def quote(
        call: QuoteInvocationSchema,
        invocation_id: InvocationID = Context(request_scope),
    ) -> None:
        if call.label == "first":
            request_open.set()
            await rejecting_host_closed.wait()
            assert "first" not in closed
        result = await call.facade.prepare_quote(
            request=QuoteRequestSchema(quantity=3, budget=Decimal("40"))
        )
        assert result.price.total == Decimal("21.75")
        assert result.price.quantity == 3
        assert (
            result.price.invocation_id is result.invocation_id is invocation_id
        )
        assert invocation_id == call.label
        event = QuotePreparedEvent.from_quote(result)
        restored = QuotePreparedEvent.from_transport(
            event.model_dump_json(), event.__event_id__
        )
        assert restored.quantity == result.price.quantity
        assert restored.total == result.price.total
        assert restored.invocation_id == invocation_id
        assert restored.__event_id__ == event.__event_id__

    async def check(facade: ServiceBFacade) -> None:
        await asyncio.gather(
            quote(QuoteInvocationSchema(facade, "first")),
            quote(QuoteInvocationSchema(facade, "second")),
        )

    async def reject(facade: ServiceBFacade) -> None:
        with pytest.raises(QuoteRejected) as caught:
            await quote(QuoteInvocationSchema(facade, "rejected"))
        assert failures == [caught.value]
        assert caught.value.reason is QuoteRejectionReason.MODULE_LIMIT_EXCEEDED

    async def run_rejecting_host() -> None:
        await request_open.wait()
        await local_provider(
            reject, ServiceBSettings(max_total=Decimal("20"))
        ).run()
        rejecting_host_closed.set()

    run = local_provider(check, ServiceBSettings(max_total=Decimal("30")))

    # when
    async with asyncio.timeout(5), asyncio.TaskGroup() as hosts:
        hosts.create_task(run.run())
        hosts.create_task(run_rejecting_host())

    # then
    assert sorted(closed) == ["first", "rejected", "second"]
    with pytest.raises(FastSproutError, match="Module activation is closed"):
        await run.facade.prepare_quote(
            QuoteRequestSchema(quantity=1, budget=Decimal("40"))
        )


@pytest.mark.parametrize("dotenv", [False, True])
async def test_restart_reloads_installed_provider_without_reviving_old_quote(
    local_provider: type[RunServiceB],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    dotenv: bool,
) -> None:
    # given
    settings_file = tmp_path / ".env"
    if dotenv:
        monkeypatch.chdir(tmp_path)
        monkeypatch.delenv("SERVICE_A_UNIT_PRICE", raising=False)
        monkeypatch.delenv("SERVICE_B_MAX_TOTAL", raising=False)
        settings_file.write_text(
            "SERVICE_A_UNIT_PRICE=7.25\nSERVICE_B_MAX_TOTAL=invalid\n"
        )

    totals: list[Decimal] = []
    request = QuoteRequestSchema(quantity=3, budget=Decimal("40"))
    price_request = PriceRequestSchema(quantity=request.quantity)
    prior: ServiceBFacade | None = None
    prior_provider: ServiceAFacade | None = None

    @inject_depends
    async def check(
        facade: ServiceBFacade,
        invocation_id: InvocationID = Context(lambda: InvocationID("restart")),
    ) -> None:
        nonlocal prior_provider
        assert run.modules == selected
        provider = run.host.get(ServiceAFacade)
        if prior is not None:
            with pytest.raises(
                FastSproutError, match="Module activation is closed"
            ):
                await prior.prepare_quote(request)
            assert prior_provider is not None
            assert provider is not prior_provider
            with pytest.raises(
                FastSproutError, match="Module activation is closed"
            ):
                await prior_provider.pricing.calculate(price_request)
        else:
            prior_provider = provider
            if dotenv:
                settings_file.write_text(
                    "SERVICE_A_UNIT_PRICE=4.00\nSERVICE_B_MAX_TOTAL=invalid\n"
                )
            else:
                monkeypatch.setenv("SERVICE_A_UNIT_PRICE", "4.00")
        quote = await facade.prepare_quote(request)
        price = await provider.pricing.calculate(price_request)
        assert price == quote.price
        assert quote.price.invocation_id is invocation_id
        totals.append(quote.price.total)

    run = local_provider(check, ServiceBSettings(max_total=Decimal("30")))
    selected = run.modules
    boot = Boot(run)

    # when
    await boot.run()
    prior = run.facade
    await boot.run()

    # then
    assert tuple(module.facade for module in selected) == (ServiceBFacade,)
    assert totals == [Decimal("21.75"), Decimal("12.00")]
    assert run.facade is not prior


async def test_cancelled_quote_clears_request_context(
    local_provider: type[RunServiceB],
) -> None:
    # given
    ready = asyncio.Event()
    closed: list[tuple[InvocationID, BaseException | None]] = []
    request = QuoteRequestSchema(quantity=3, budget=Decimal("40"))

    async def request_scope(
        call: QuoteInvocationSchema,
    ) -> AsyncGenerator[InvocationID, None]:
        invocation_id = InvocationID(call.label)
        try:
            yield invocation_id
        finally:
            closed.append((invocation_id, sys.exception()))

    @action
    async def quote(
        call: QuoteInvocationSchema,
        invocation_id: InvocationID = Context(request_scope),
    ) -> None:
        result = await call.facade.prepare_quote(request)
        assert result.price.total == Decimal("21.75")
        assert (
            result.price.invocation_id is result.invocation_id is invocation_id
        )
        assert invocation_id == call.label
        if call.label == "cancelled":
            ready.set()
            await asyncio.Future[None]()

    async def check(facade: ServiceBFacade) -> None:
        async with asyncio.timeout(5), asyncio.TaskGroup() as requests:
            cancelled = requests.create_task(
                quote(QuoteInvocationSchema(facade, "cancelled"))
            )
            await ready.wait()
            cancelled.cancel("client disconnected")
            with pytest.raises(asyncio.CancelledError) as error:
                await cancelled
            assert closed == [(InvocationID("cancelled"), error.value)]
            await quote(QuoteInvocationSchema(facade, "next"))

    # when
    await local_provider(check, ServiceBSettings(max_total=Decimal("30"))).run()

    # then
    first, second = closed
    assert first[0] == "cancelled"
    assert second == (InvocationID("next"), None)


@pytest.mark.parametrize(
    ("variable", "field"),
    [
        ("SERVICE_A_UNIT_PRICE", "unit_price"),
        ("SERVICE_B_MAX_TOTAL", "max_total"),
    ],
)
@pytest.mark.parametrize("dotenv", [False, True])
async def test_invalid_module_environment_fails_before_adapter_startup(
    local_provider: type[RunServiceB],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    variable: str,
    field: str,
    dotenv: bool,
) -> None:
    # given
    if dotenv:
        monkeypatch.chdir(tmp_path)
        monkeypatch.delenv(variable, raising=False)
        (tmp_path / ".env").write_text(f"{variable}=invalid\n")
    else:
        monkeypatch.setenv(variable, "invalid")

    async def check(facade: ServiceBFacade) -> None:
        pytest.fail("adapter started with invalid module settings")

    with pytest.raises(FastSproutError, match=field):
        await local_provider(check, None).run()


@pytest.mark.parametrize(("budget", "maximum"), [("20", "30"), ("40", "20")])
async def test_quote_rejected(
    local_provider: type[RunServiceB], budget: str, maximum: str
) -> None:
    @inject_depends
    async def check(
        facade: ServiceBFacade,
        invocation_id: InvocationID = Context(lambda: InvocationID("rejected")),
    ) -> None:
        with pytest.raises(QuoteRejected):
            await facade.prepare_quote(
                QuoteRequestSchema(quantity=3, budget=Decimal(budget))
            )

    await local_provider(
        check, ServiceBSettings(max_total=Decimal(maximum))
    ).run()
