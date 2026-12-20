"""Report invalid native field resolution and release its cache."""

from collections.abc import Callable
from contextlib import AsyncExitStack
from typing import ClassVar

import pytest
from fastapi import BackgroundTasks
from starlette.requests import HTTPConnection, Request
from starlette.responses import Response

import fastsprout.interfaces.rest.implementation.field_resolution as fields
from fastsprout.core.depends.scope import dependency_resources
from fastsprout.core.exceptions import FastSproutError


def test_invalid_dependency_override_reports_framework_error() -> None:
    # given
    def provider() -> int:
        return 1

    class InvalidOverrides:
        dependency_overrides: ClassVar[dict[Callable[..., object], int]] = {
            provider: 2
        }

    overrides = fields.ActionOverrides(InvalidOverrides(), AsyncExitStack())

    # when
    with pytest.raises(FastSproutError, match="must be callable, got int"):
        overrides.get(provider, provider)


async def test_invalid_generator_provider_reports_framework_error() -> None:
    # given
    overrides = fields.ActionOverrides(None, AsyncExitStack())

    # when
    with pytest.raises(
        FastSproutError, match="Expected a generator from dependency, got int"
    ):
        await overrides.enter(lambda: 1, {})


async def test_native_field_requires_request_route_and_scope() -> None:
    # given
    def provider() -> int:
        return 1

    request = Request({"type": "http"})
    connection = HTTPConnection({"type": "http"})
    background = BackgroundTasks()
    response = Response()

    # when
    with pytest.raises(FastSproutError, match="request or WebSocket"):
        await fields.resolve_native_field(
            object(), provider, connection, background, response, use_cache=True
        )
    with pytest.raises(FastSproutError, match="action resource scope"):
        await fields.resolve_native_field(
            object(), provider, request, background, response, use_cache=True
        )
    async with AsyncExitStack() as stack:
        token = dependency_resources.set(stack)
        try:
            with pytest.raises(FastSproutError, match="active route"):
                await fields.resolve_native_field(
                    object(),
                    provider,
                    request,
                    background,
                    response,
                    use_cache=True,
                )
        finally:
            dependency_resources.reset(token)


async def test_native_cache_is_removed_when_action_finishes() -> None:
    # given
    async with AsyncExitStack() as stack:
        first = fields.action_cache(stack)
        second = fields.action_cache(stack)
        active = fields.native_caches.get()

        # when
        assert first is second
        assert active is not None
        assert stack in active

    # then
    assert stack not in active
