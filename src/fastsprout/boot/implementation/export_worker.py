"""Run optional project exports without application environment variables."""

import json
import sys
from pathlib import Path

from fastsprout.core import FastSproutError

from .documentation_export import documentation
from .module_documents import module_documents
from .module_graph import dependency_reference, module_diagram
from .settings_export import configuration
from .worker_application import worker_application

__all__: list[str] = []


def main() -> None:
    application, mode, destination, search_paths, operation, services, graph = (
        sys.argv[1:]
    )
    selected = worker_application(application, mode, search_paths)
    if operation == "settings":
        result: object = configuration(selected)
    elif operation == "docs":
        reference = documentation(selected, services=services == "true")
        guides = module_documents(selected)
        _, settings_reference = configuration(selected)
        reference += (
            "\n## Configuration\n\n[Module settings](configuration.md)\n"
        )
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
        reference += "\n## Module dependencies\n\n" + dependency_reference(
            selected
        )
        if graph == "true":
            diagram = module_diagram(selected)
            reference += (
                f"\n```mermaid\n{diagram}```\n"
                if diagram
                else "\nNo modules selected.\n"
            )
        result = (reference, guides, settings_reference)
    else:
        raise FastSproutError(f"Unknown project export: {operation}")
    Path(destination).write_text(json.dumps(result), encoding="utf-8")


if __name__ == "__main__":
    main()
