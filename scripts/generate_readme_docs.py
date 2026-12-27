import ast
import os
import re
from itertools import groupby
from pathlib import Path

from docs_nav import render_example_output, run_python_example, source_fence
from example_navigation import (
    Navigation,
    example_parts,
    example_sections,
    shared_name,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES_DIR = ROOT / "examples"
LEARN_DIR = ROOT / "docs/learn/examples"

README_BRAND = (
    "# FastSprout\n\n"
    '<img src="https://fastsprout.dev/dev/assets/fastsprout-mark.svg" alt="FastSprout logo" width="100" height="100">\n\n'
)
DOCS_BRAND = (
    "# FastSprout { .fs-visually-hidden }\n\n"
    '<div class="fs-brand" aria-label="FastSprout">\n'
    '  <img src="assets/fastsprout-mark.svg" alt="" width="100" height="100">\n'
    "  <span>FastSprout</span>\n"
    "</div>\n\n"
)
project_readme = (ROOT / "README.md").read_text(encoding="utf-8")
if not project_readme.startswith(README_BRAND):
    raise ValueError("README.md brand header changed")
lead, home = project_readme[len(README_BRAND) :].split("\n\n", 1)
DOCS_BRAND += f'<p class="fs-lead">{lead.strip("*")}</p>\n\n'
home = home.replace(
    "[Runnable examples](https://fastsprout.dev/dev/learn/examples/)",
    "[Runnable examples](learn/examples/index.md)",
)
home = home.replace(
    "[Documentation](https://fastsprout.dev/dev/)", "[Features](features.md)"
)
(ROOT / "docs/index.md").write_text(DOCS_BRAND + home, encoding="utf-8")
(ROOT / "docs/security.md").write_text(
    (ROOT / "SECURITY.md").read_text(encoding="utf-8"), encoding="utf-8"
)

LAYER_DESCRIPTION = {
    "core": """The core layer defines typed schemas, fields, actions, and DTO
visibility shared by the other layers. Run from the repository root:

```bash
uv run python {example}
```

The SQL entity examples need `--extra data-sql`.
""",
    "actions": """Actions are ordinary async functions or callable classes.
Services group them into a typed API, and workflows connect them by Python
reference. Run from the repository root:

```bash
uv run --extra standard python {example}
```
""",
    "data": """The data layer routes entities to persistence backends through DataR.
It provides CRUD capabilities, streams, joins, and data events. The SQL
examples use in-memory SQLite and the development dependency `aiosqlite`.
Run from the repository root:

```bash
uv run --extra data-sql --extra events python {example}
```
""",
    "interfaces/cli": """Run a command with Pydantic validation and shell completion.
```bash
uv run --extra cli python {example} quote --item-count 2
```""",
    "interfaces/tui": "Run `uv run --extra tui fastsprout boot run --application examples.interfaces.tui.01_commands.01_stock:boot` from the repository root.",
    "interfaces/events": """The Events interface publishes events through EventBus, delivers them
to subscribers, tracks results, and runs scheduled publishers and middleware.
The action publisher example also uses the modular extra. Run from the repository root:

```bash
uv run --extra events --extra modular python {example}
```
""",
    "interfaces/rest": """Run the examples from the repository root. The HTTP examples use
FastSprout's `TestREST` to run the application lifespan and send requests in-process.
The WebSocket example uses FastAPI's WebSocket test client.

```bash
uv run --extra rest --extra testing python {example}
```

To serve [01_validate_request.py](03_requests/01_validate_request.py) over HTTP, start Gunicorn.

```bash
uv run --extra rest gunicorn -k asgi --asgi-lifespan on examples.interfaces.rest.03_requests.01_validate_request:app
```

Open `http://127.0.0.1:8000/api/01-validate-request/v0/docs` for Swagger UI.
""",
    "testing": """Pytest fixtures and tests declare typed BDD phases. Share cases
through fixtures and base classes; property tests use Hypothesis. Database
contexts prepare isolated tables and restore entity bindings. Run container
examples with Docker using pytest -m integration.
Run from the repository root:

```bash
uv run --extra testing-data --extra testing-events pytest -p fastsprout.testing.core.plugin -o addopts= {example}
```

Run the REST example without a server or a container:

```bash
uv run --extra rest --extra testing pytest -p fastsprout.testing.core.plugin -o addopts= examples/testing/04_interfaces/01_rest.py
```

Run the shared service contract examples:

```bash
uv run --extra rest --extra testing-data pytest -p fastsprout.testing.core.plugin -o addopts= examples/testing/05_contracts/*.py
```
""",
}


def summary(path: Path) -> str:
    docstring = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8")))
    return docstring.splitlines()[0] if docstring else ""


def description(path: Path) -> str:
    docstring = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8")))
    if not docstring:
        return example_parts(path)[-1][1] + "."
    return "\n".join(
        line for line in docstring.splitlines() if not line.startswith("Run:")
    ).strip()


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9-]", "", name.lower().replace(" ", "-"))


def example_page(layer: str, example: Path) -> tuple[Path, str]:
    parts = example_parts(example)
    folders = [f"{number}-{slug(title)}" for number, title in parts[:-1]]
    number, title = parts[-1]
    page = LEARN_DIR / layer / Path(*folders) / f"{number}-{slug(title)}.md"
    source = example.relative_to(ROOT).as_posix()
    fence = source_fence(example)
    setup = []
    if layer == "interfaces/rest":
        guide = Path(os.path.relpath(ROOT / "docs/guide/rest.md", page.parent))
        setup = [f"[Run this example]({guide.as_posix()}#run-an-example).", ""]
    content = [
        f"# {number}. {title}",
        "",
        f"<!-- example-source: {source} -->",
        "",
        description(example),
        "",
        *setup,
        "## Source",
        "",
        f"{fence}{{.python}}",
        f'--8<-- "{source}"',
        fence,
        "",
        "## Result",
        "",
        "```text",
        run_python_example(example, ROOT),
        "```",
        "",
    ]
    return page, "\n".join(content)


def index_links(items: Navigation, depth: int = 0) -> list[str]:
    lines = []
    for item in items:
        label, target = next(iter(item.items()))
        indentation = "  " * depth
        if isinstance(target, str):
            url = target.removeprefix("learn/examples/")
            lines.append(f"{indentation}- [{label}]({url})")
        else:
            lines.append(f"{indentation}- **{label}**")
            lines.extend(index_links(target, depth + 1))
    return lines


learn = [
    "# Examples",
    "",
    "Find an example by layer. Each page shows the code and its recorded output.",
    "",
]
generated: dict[str, set[Path]] = {}
readmes: dict[Path, str] = {}
pages: dict[Path, str] = {}

for layer, layer_description in LAYER_DESCRIPTION.items():
    examples = sorted(
        (
            path
            for path in (EXAMPLES_DIR / layer).rglob("*.py")
            if path.stem.partition("_")[0].isdigit()
            and path.read_text(encoding="utf-8").strip()
        ),
        key=example_parts,
    )
    generated[layer] = set()
    if not examples:
        continue
    if layer != "actions":
        first_example = examples[0].relative_to(ROOT).as_posix()
        layer_readme = [
            f"# {layer.rsplit('/', 1)[-1].upper()} Examples",
            "",
            layer_description.format(example=first_example).rstrip(),
            "",
        ]
        for number, grouped in groupby(
            examples, key=lambda path: example_parts(path)[0][0]
        ):
            variants = list(grouped)
            title = shared_name(
                [example_parts(path)[0][1] for path in variants]
            )
            layer_readme.extend(
                (
                    f"## {number}. {title or 'Examples'}",
                    "",
                    "| File | Shows |",
                    "| --- | --- |",
                )
            )
            for path in variants:
                relative = path.relative_to(EXAMPLES_DIR / layer).as_posix()
                layer_readme.append(
                    f"| [{relative}]({relative}) | {summary(path)} |"
                )
            layer_readme.append("")
        readmes[EXAMPLES_DIR / layer / "README.md"] = (
            "\n".join(layer_readme).rstrip() + "\n"
        )

    for example in examples:
        page, content = example_page(layer, example)
        generated[layer].add(page)
        pages[page] = content

for path, content in readmes.items():
    path.write_text(content, encoding="utf-8")
for layer, expected in generated.items():
    layer_docs = LEARN_DIR / layer
    layer_docs.mkdir(parents=True, exist_ok=True)
    for old_page in layer_docs.rglob("*.md"):
        if old_page in expected:
            continue
        content = old_page.read_text(encoding="utf-8")
        if (
            "<!-- example-source:" in content
            or "<!-- generated-examples:" in content
        ):
            old_page.unlink()
for path, content in pages.items():
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

generated_layers = (layer for layer in LAYER_DESCRIPTION if generated[layer])
for label, items in example_sections(ROOT / "docs", generated_layers).items():
    learn.extend((f"## {label}", ""))
    learn.extend(index_links(items))
    learn.append("")

if (LEARN_DIR / "modular/index.md").is_file():
    learn.extend(
        (
            "## Modular and Boot",
            "",
            "- [Run two modules with Boot](modular/index.md)",
            "",
        )
    )

LEARN_DIR.mkdir(parents=True, exist_ok=True)
(LEARN_DIR / "index.md").write_text(
    "\n".join(learn).rstrip() + "\n", encoding="utf-8"
)

for page in sorted((ROOT / "docs").rglob("*.md")):
    if page.is_relative_to(LEARN_DIR):
        continue
    content = page.read_text(encoding="utf-8")
    if "<!-- example-source:" in content:
        page.write_text(render_example_output(content, ROOT), encoding="utf-8")
