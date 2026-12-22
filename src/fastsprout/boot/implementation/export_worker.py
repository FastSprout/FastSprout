"""Run optional project exports without application environment variables."""

import json
import sys
from pathlib import Path

from fastsprout.boot.startup import StartupSettings, select_mode
from fastsprout.core import FastSproutError

from .documentation_export import documentation
from .module_documents import module_documents
from .settings_export import configuration

__all__: list[str] = []


def main() -> None:
    application, mode, destination, search_paths, operation, services = (
        sys.argv[1:]
    )
    paths: object = json.loads(search_paths)
    if not isinstance(paths, list) or not all(
        isinstance(path, str) for path in paths
    ):
        raise FastSproutError("Invalid project export search path")
    sys.path[:] = list(
        dict.fromkeys(str(Path(path).resolve()) for path in (*paths, *sys.path))
    )
    selected = select_mode(
        StartupSettings(application=application, mode=mode or None)
    )
    if operation == "settings":
        result: object = configuration(selected)
    elif operation == "docs":
        reference = documentation(selected, services=services == "true")
        guides = module_documents(selected)
        indexes = sorted(
            name
            for name in guides
            if name.count("/") == 1 and name.endswith("/index.md")
        )
        if indexes:
            reference += "\n## Module guides\n\n" + "".join(
                f"- [{name.partition('/')[0]}](modules/{name})\n"
                for name in indexes
            )
        result = (reference, guides)
    else:
        raise FastSproutError(f"Unknown project export: {operation}")
    Path(destination).write_text(json.dumps(result), encoding="utf-8")


if __name__ == "__main__":
    main()
