"""Build a module graph without installing documentation tools."""

import json
import sys
from pathlib import Path

from .module_graph import module_graph
from .worker_application import worker_application

__all__: list[str] = []


def main() -> None:
    application, mode, destination, search_paths, _, _, _ = sys.argv[1:]
    selected = worker_application(application, mode, search_paths)
    Path(destination).write_text(
        json.dumps(module_graph(selected)), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
