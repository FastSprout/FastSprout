import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest
from fastapi import Request
from fastapi.responses import JSONResponse

from fastsprout.interfaces.rest.metadata import write_exception_docs


def prepare_metadata(
    source: Path, metadata: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if metadata == "absent":
        return
    path = write_exception_docs(load_module(source, monkeypatch))
    if metadata.endswith("stale"):
        source.write_text(source.read_text().replace("404", "409"))
    elif metadata == "deep":
        depth = 10_000
        path.write_text("[" * depth + "0" + "]" * depth)
    elif metadata in {"legacy", "wrong_module"}:
        rewrite_metadata(path, metadata)


def rewrite_metadata(path: Path, metadata: str) -> None:
    document = json.loads(path.read_text())
    if metadata == "wrong_module":
        document["module"] = "unrelated_facade"
    else:
        document["code"] = document["code"][sys.flags.optimize]
        del document["descriptions"]
        document["functions"]["read_item"].extend(
            [
                [],
                [42, "HTTPException", 429],
                ["fastapi", "MissingException", 429],
            ]
        )
    path.write_text(json.dumps(document))


async def gone(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "gone"}, status_code=410)


def load_module(path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location("bytecode_facade", path)
    if spec is None or spec.loader is None:
        pytest.fail(f"Cannot load {path}")
    loaded = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, loaded)
    spec.loader.exec_module(loaded)
    return loaded
