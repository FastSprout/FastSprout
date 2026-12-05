"""Run the installed Service A and B packages as a modular monolith."""

import asyncio
from collections.abc import Sequence
from decimal import Decimal

from pydantic_settings import BaseSettings
from service_b.facade import InvocationID, QuoteRequest, ServiceBFacade
from service_b.module import module

from fastsprout.actions import action
from fastsprout.boot import Boot, Hostable
from fastsprout.core import Context
from fastsprout.modular import Facadeable, Moduleable


@action
async def show_quote(
    facade: ServiceBFacade,
    invocation_id: InvocationID = Context(lambda: InvocationID("quote-1")),
) -> None:
    quote = await facade.prepare_quote(
        QuoteRequest(quantity=3, budget=Decimal("100"))
    )
    assert quote.price.invocation_id is quote.invocation_id is invocation_id
    print(
        f"{invocation_id}: {quote.price.quantity} items, total {quote.price.total}"
    )


class QuoteAdapter:
    modules: Sequence[Moduleable[Facadeable, BaseSettings]] = ()

    def include(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.modules = (*self.modules, *modules)

    async def __call__(self, host: Hostable) -> None:
        await show_quote(host.get(ServiceBFacade))


async def main() -> None:
    adapter = QuoteAdapter()
    adapter.include(module)
    await Boot(adapter).run()


if __name__ == "__main__":
    asyncio.run(main())
