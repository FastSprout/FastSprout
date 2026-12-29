"""Run the installed Service A and B packages as a modular monolith."""

import asyncio
from typing import Sequence

from service_b.facade import InvocationID, QuoteRequestSchema, ServiceBFacade
from service_b.module import module

from fastsprout.boot import Boot, Hostable
from fastsprout.core import Context, Decimal, inject_depends
from fastsprout.modular import BaseSettings, Facadeable, Moduleable


@inject_depends
async def show_quote(
    facade: ServiceBFacade,
    invocation_id: InvocationID = Context(lambda: InvocationID("quote-1")),
) -> None:
    quote = await facade.prepare_quote(
        QuoteRequestSchema(quantity=3, budget=Decimal("100"))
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


adapter = QuoteAdapter()
adapter.include(module)
boot = Boot(adapter)


async def main() -> None:
    await boot.run()


if __name__ == "__main__":
    asyncio.run(main())
