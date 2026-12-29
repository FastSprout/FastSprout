"""Work through a queue with keyboard shortcuts and session state.

Install `fastsprout[tui,testing]`. Save as `queue_app.py` and run `fastsprout boot run --application queue_app:boot`.
Press F6 to inspect the queue, F7 to finish the first job and F6 again.
The queue resets when you exit. Run `python queue_app.py` for a headless check.
"""

import asyncio

from fastsprout.actions import Service, action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.tui import TUI, ComposeResult, View
from fastsprout.modular import Facade, Module
from fastsprout.testing.tui import BaseTestTUI


class QueueSchema(BaseSchema):
    next_job: str | None
    remaining: int


class QueueService(Service):
    def __init__(self) -> None:
        self.jobs = ["Review order", "Print label", "Dispatch parcel"]

    @action
    async def inspect_jobs(self) -> QueueSchema:
        return QueueSchema(
            next_job=self.jobs[0] if self.jobs else None,
            remaining=len(self.jobs),
        )

    @action
    async def finish(self) -> QueueSchema:
        if self.jobs:
            self.jobs.pop(0)
        return await self.inspect_jobs()


class DispatchFacade(Facade):
    queue: QueueService


# --8<-- [start:dispatch-view]
class DispatchView(View):
    BINDINGS = (
        ("f6", QueueService.inspect_jobs, "Inspect"),
        ("f7", QueueService.finish, "Finish next"),
    )

    def compose(self) -> ComposeResult:
        yield self.get(DispatchFacade).queue


# --8<-- [end:dispatch-view]


dispatch = Module(DispatchFacade)
terminal = TUI(DispatchView)
terminal.include(dispatch)
boot = Boot(terminal)


class TestDispatch(BaseTestTUI[DispatchView]):
    modules = (dispatch,)

    async def test_finish_job(self) -> None:
        async with self.session() as (app, pilot):
            await pilot.press("f7")
            await pilot.pause()
            assert app.view is not None
            queue = app.view.get(DispatchFacade).queue
            result = await queue.inspect_jobs()
            assert result.remaining == 2
            print(result.next_job, result.remaining)


if __name__ == "__main__":
    asyncio.run(TestDispatch().test_finish_job())
