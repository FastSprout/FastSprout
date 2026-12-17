import pytest

from fastsprout.boot import Boot
from fastsprout.core import Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_cyclic_public_group_fails_before_rest_starts() -> None:
    @rest
    class LoopService:
        child: "LoopService"

        def __init__(self) -> None:
            self.child = self

    class Public(Facade):
        loop: LoopService

        def __init__(self, loop: LoopService = Depends()) -> None:
            self.loop = loop

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    with pytest.raises(
        FastSproutError, match=r"Cyclic public action group .*Loop"
    ):
        async with app.router.lifespan_context(app):
            pass
