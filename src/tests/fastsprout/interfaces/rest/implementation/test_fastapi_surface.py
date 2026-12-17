"""Detect new FastAPI route options that need an integration decision."""

from inspect import signature
from typing import get_args, get_type_hints

from fastapi import FastAPI, status
from fastapi.routing import APIRouter

from fastsprout.interfaces.rest.declaration import RouteOptions, rest
from fastsprout.interfaces.rest.implementation.openapi import (
    OPENAPI_METADATA,
    RootFastAPI,
)
from fastsprout.interfaces.rest.status import HttpStatus


def test_fastapi_app_options_are_accounted_for() -> None:
    native = signature(FastAPI).parameters
    versioned = {
        *OPENAPI_METADATA,
        "debug",
        "docs_url",
        "openapi_url",
        "redoc_url",
        "root_path_in_servers",
        "servers",
        "swagger_ui_init_oauth",
        "swagger_ui_oauth2_redirect_url",
        "swagger_ui_parameters",
        "version",
    }
    router = {
        "callbacks",
        "default_response_class",
        "dependencies",
        "deprecated",
        "generate_unique_id_function",
        "include_in_schema",
        "redirect_slashes",
        "responses",
        "strict_content_type",
    }
    # These options run once on the parent or already apply across its mount.
    root = {
        "exception_handlers",
        "extra",
        "form_limits",
        "lifespan",
        "max_body_size",
        "middleware",
        "on_shutdown",
        "on_startup",
        "openapi_prefix",
        "root_path",
        "routes",
        "telemetry",
    }

    assert signature(RootFastAPI).parameters == native
    missing = native.keys() - versioned - router - root
    assert not missing, f"Unaccounted FastAPI app options: {sorted(missing)}"


def test_fastapi_router_options_are_accounted_for() -> None:
    native = signature(APIRouter).parameters.keys()
    mounted = {
        "callbacks",
        "default",
        "default_response_class",
        "dependencies",
        "dependency_overrides_provider",
        "deprecated",
        "generate_unique_id_function",
        "include_in_schema",
        "max_body_size",
        "prefix",
        "redirect_slashes",
        "responses",
        "route_class",
        "strict_content_type",
        "tags",
    }
    root = {"form_limits", "lifespan", "on_shutdown", "on_startup", "routes"}

    missing = native - mounted - root
    assert not missing, f"Unaccounted FastAPI router options: {sorted(missing)}"


def test_fastapi_http_status_names_are_accounted_for() -> None:
    native = {name for name in dir(status) if name.startswith("HTTP_")}
    declared = set(get_args(HttpStatus.__value__))

    assert declared == native


def test_fastapi_route_options_are_accounted_for() -> None:
    # given
    native = signature(APIRouter.add_api_route).parameters.keys()
    declared = RouteOptions.__annotations__.keys()
    # These are supplied by the action, method decorator, or return annotation.
    action_contract = {
        "self",
        "path",
        "endpoint",
        "methods",
        "status_code",
        "response_class",
        "response_model",
    }

    # when
    missing = native - declared - action_contract

    # then
    assert not missing, f"Unaccounted FastAPI route options: {sorted(missing)}"


def test_fastapi_websocket_options_are_accounted_for() -> None:
    native = signature(APIRouter.add_api_websocket_route).parameters.keys()
    (declared,) = get_args(get_type_hints(rest.websocket)["options"])
    missing = (
        native - declared.__annotations__.keys() - {"self", "path", "endpoint"}
    )
    assert not missing, (
        f"Unaccounted FastAPI WebSocket options: {sorted(missing)}"
    )
