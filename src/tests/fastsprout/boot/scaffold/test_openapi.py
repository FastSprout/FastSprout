"""Generate a REST package from a local contract before touching the destination."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastsprout.boot.cli import boot
from fastsprout.boot.scaffold import generate_module
from fastsprout.core import FastSproutError


def test_openapi_project(tmp_path: Path) -> None:
    source = tmp_path / "openapi.json"
    target = tmp_path / "inventory"
    item = {
        "content": {
            "application/json": {
                "schema": {"$ref": "#/components/schemas/Item"}
            }
        }
    }
    source.write_text(
        json.dumps(
            {
                "openapi": "3.1.0",
                "paths": {
                    "/reset": {"delete": {"responses": {"204": {}}}},
                    "/items/{id}": {
                        "parameters": [
                            {
                                "in": "path",
                                "name": "id",
                                "schema": {"type": "integer", "minimum": 1},
                                "required": True,
                            }
                        ],
                        "get": {
                            "operationId": "getItem",
                            "responses": {"200": item},
                        },
                        "put": {
                            "requestBody": {"required": True, **item},
                            "responses": {"200": item},
                        },
                    },
                    "/items": {
                        "post": {
                            "requestBody": {"required": True, **item},
                            "responses": {"201": item},
                        }
                    },
                },
                "components": {
                    "schemas": {
                        "Item": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string", "minLength": 1},
                                "tags": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                                "category": {
                                    "type": "object",
                                    "properties": {"label": {"type": "string"}},
                                },
                            },
                            "required": ["name"],
                        }
                    }
                },
            }
        )
    )
    result = CliRunner().invoke(
        boot,
        [
            "boot",
            "new",
            "inventory",
            "--openapi",
            str(source),
            "--destination",
            str(target),
            "--no-lock",
            "--no-git",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "fastsprout[rest]" in (target / "pyproject.toml").read_text()
    assert not list(target.rglob("*pricing*"))
    operations = (target / "src/inventory/actions/service.py").read_text()
    assert "@all_in\nclass InventoryService:" in operations
    assert "Depends()" not in operations
    assert 'operation_id="getItem"' in operations
    assert "HTTP_201_CREATED" in operations
    assert "get_item" in operations
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q"], cwd=target, check=True
    )


@pytest.mark.parametrize(
    "document",
    [
        '{"openapi":"2.0","paths":{}}',
        '{"openapi":"3.0.1","paths":{}}',
        '{"openapi":"3.0.1","paths":{"/x":{"get":{"responses":{"200":{"content":{"application/json":{"schema":{"$ref":"https://example.org/model"}}}}}}}}}',
        '{"openapi":"3.0.1","paths":{"/x/{id}":{"get":{"responses":{"204":{}}}}}}',
    ],
)
def test_bad_input_never_creates_project(tmp_path: Path, document: str) -> None:
    source = tmp_path / "openapi.json"
    source.write_text(document)
    target = tmp_path / "inventory"
    with pytest.raises(FastSproutError):
        generate_module(
            "inventory", target, openapi=source, git=False, lock=False
        )
    assert not target.exists()


@pytest.mark.parametrize(
    ("path_item", "reason"),
    [
        ({"get": "missing"}, "Invalid operation"),
        (
            {"get": {"operationId": "class", "responses": {"204": {}}}},
            "Invalid Python",
        ),
        ({"get": {"responses": {"200": {}}}}, "application/json"),
        (
            {"post": {"requestBody": {}, "responses": {"204": {}}}},
            "required JSON",
        ),
        ({"trace": {"responses": {"204": {}}}}, "Unsupported operation"),
        (
            {"get": {"operationId": "rest", "responses": {"204": {}}}},
            "reserved action",
        ),
        ({"get": {"responses": {"404": {}}}}, "success response"),
    ],
)
def test_invalid_operations(
    tmp_path: Path, path_item: dict[str, object], reason: str
) -> None:
    source = tmp_path / "openapi.json"
    source.write_text(
        json.dumps({"openapi": "3.1.0", "paths": {"/items": path_item}})
    )
    with pytest.raises(FastSproutError, match=reason):
        generate_module(
            "inventory",
            tmp_path / "inventory",
            openapi=source,
            git=False,
            lock=False,
        )


@pytest.mark.parametrize(
    ("shape", "reason"),
    [
        ({"type": "unknown"}, "Unsupported OpenAPI"),
        ({"type": "string"}, "object payload"),
        ({"$ref": "#/components/schemas/Scalar"}, "Expected an object"),
        (
            {
                "type": "object",
                "properties": {
                    "item-id": {"type": "integer"},
                    "item_id": {"type": "integer"},
                },
            },
            "Duplicate field",
        ),
        (
            {
                "type": "object",
                "properties": {
                    "one": {"$ref": "#/components/schemas/Item"},
                    "two": {"$ref": "#/components/schemas/ItemSchema"},
                },
            },
            "Duplicate schema",
        ),
    ],
)
def test_invalid_responses(
    tmp_path: Path, shape: dict[str, object], reason: str
) -> None:
    source = tmp_path / "openapi.json"
    response = {"content": {"application/json": {"schema": shape}}}
    source.write_text(
        json.dumps(
            {
                "openapi": "3.1.0",
                "paths": {"/items": {"get": {"responses": {"200": response}}}},
                "components": {
                    "schemas": {
                        "Scalar": {"type": "integer"},
                        "Item": {"type": "object"},
                        "ItemSchema": {"type": "object"},
                    }
                },
            }
        )
    )
    with pytest.raises(FastSproutError, match=reason):
        generate_module(
            "inventory",
            tmp_path / "inventory",
            openapi=source,
            git=False,
            lock=False,
        )
