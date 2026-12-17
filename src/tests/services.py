from asyncio import get_running_loop, sleep, timeout
from collections.abc import Awaitable, Callable
from os import getenv


async def wait_for_service(connect: Callable[[], Awaitable[None]]) -> None:
    startup_timeout = float(getenv("TEST_SERVICE_STARTUP_TIMEOUT", "120"))
    deadline = get_running_loop().time() + startup_timeout
    while True:
        try:
            async with timeout(5):
                await connect()
        except Exception:
            if get_running_loop().time() >= deadline:
                raise
            await sleep(1)
        else:
            return
