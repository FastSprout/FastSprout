"""Add generated example pages to the Examples navigation."""

import re
from collections.abc import Iterable
from itertools import groupby, takewhile
from pathlib import Path

TITLE_WORDS = {
    "api": "API",
    "cli": "CLI",
    "tui": "TUI",
    "crud": "CRUD",
    "datar": "DataR",
    "dataf": "DataF",
    "s3": "S3",
    "urls": "URLs",
    "dto": "DTO",
    "orm": "ORM",
    "pyd": "Pydantic",
    "rest": "REST",
    "mcp": "MCP",
    "grpc": "gRPC",
    "sql": "SQL",
    "sqlite": "SQLite",
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
    "mariadb": "MariaDB",
    "rabbitmq": "RabbitMQ",
    "nats": "NATS",
}

type Navigation = list[dict[str, str | Navigation]]


def example_parts(path: Path) -> tuple[tuple[int, str], ...]:
    """Read numbered chapters from parent directories and the filename."""
    chapters = [
        name
        for name in path.parts[:-1]
        if re.fullmatch(r"\d+_[a-z][a-z0-9_]*", name)
    ]
    return tuple(
        part for name in (*chapters, path.stem) for part in numbered_parts(name)
    )


def numbered_parts(name: str) -> tuple[tuple[int, str], ...]:
    parts: list[tuple[int, str]] = []
    number: int | None = None
    words: list[str] = []
    for token in name.replace("-", "_").split("_"):
        if token.isdecimal():
            if number is not None:
                parts.append((number, title_words(words)))
            number, words = int(token), []
        else:
            words.append(token)
    if number is None or not words:
        raise ValueError(f"Example needs a numbered name: {name}")
    parts.append((number, title_words(words)))
    return tuple(parts)


def title_words(words: list[str]) -> str:
    return " ".join(TITLE_WORDS.get(word, word.title()) for word in words)


def common_words(words: list[list[str]]) -> list[str]:
    return [
        parts[0]
        for parts in takewhile(
            lambda parts: len(set(parts)) == 1,
            zip(*words, strict=False),
        )
    ]


def shared_name(titles: list[str]) -> str:
    words = [title.split() for title in titles]
    prefix = common_words(words)
    if prefix:
        return " ".join(prefix)
    suffix = common_words([list(reversed(item)) for item in words])
    return " ".join(reversed(suffix))


def relative_name(title: str, common: str) -> str:
    if title == common:
        return "Overview"
    if title.startswith(f"{common} "):
        return title[len(common) + 1 :]
    if title.endswith(f" {common}"):
        return title[: -len(common) - 1]
    return title


def page_title(page: Path) -> str:
    return page.read_text(encoding="utf-8").splitlines()[0][2:]


def example_pages(docs_dir: Path, layer: str) -> Navigation:
    layer_dir = docs_dir / "learn" / "examples" / layer
    pages = sorted(
        (
            page
            for page in layer_dir.rglob("*.md")
            if "<!-- example-source:" in page.read_text(encoding="utf-8")
        ),
        key=lambda page: tuple(
            (int(part.partition("-")[0]), part)
            for part in page.relative_to(layer_dir).parts
        ),
    )
    return example_nav(pages, layer_dir, layer)


def example_sections(
    docs_dir: Path, layers: Iterable[str]
) -> dict[str, Navigation]:
    sections: dict[str, Navigation] = {}
    for layer in layers:
        pages = example_pages(docs_dir, layer)
        if not pages:
            continue
        group, _, name = layer.partition("/")
        section = sections.setdefault(title_words([group]), [])
        if name:
            section.append({title_words([name]): pages})
        else:
            section.extend(pages)
    return sections


def example_nav(
    pages: list[Path], layer_dir: Path, layer: str, depth: int = 0
) -> Navigation:
    items: Navigation = []
    for name, grouped in groupby(
        pages, key=lambda page: page.relative_to(layer_dir).parts[depth]
    ):
        descendants = list(grouped)
        if name.endswith(".md"):
            page = descendants[0]
            relative = page.relative_to(layer_dir).as_posix()
            items.append(
                {page_title(page): f"learn/examples/{layer}/{relative}"}
            )
        else:
            number, title = example_parts(Path(name))[0]
            items.append(
                {
                    f"{number}. {title}": example_nav(
                        descendants, layer_dir, layer, depth + 1
                    )
                }
            )
    return items


def on_config(config):
    examples: Navigation = [{"Overview": "learn/examples/index.md"}]
    docs_dir = Path(config["docs_dir"])
    layers = (
        "core",
        "actions",
        "data",
        "interfaces/cli",
        "interfaces/tui",
        "interfaces/events",
        "interfaces/rest",
        "interfaces/mcp",
        "interfaces/grpc",
        "interfaces/web",
        "testing",
    )
    examples.extend(
        {label: pages}
        for label, pages in example_sections(docs_dir, layers).items()
    )
    examples.append({"Modular and Boot": "learn/examples/modular/index.md"})
    for item in config["nav"]:
        if "Examples" in item:
            item["Examples"] = examples
            break
    return config


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9-]", "", name.lower().replace(" ", "-"))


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


def layer_index(
    root: Path, layer: str, layer_description: str, examples: dict[Path, str]
) -> str:
    first_example = next(iter(examples)).relative_to(root).as_posix()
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
        title = shared_name([example_parts(path)[0][1] for path in variants])
        layer_readme.extend(
            (
                f"## {number}. {title or 'Examples'}",
                "",
                "| File | Shows |",
                "| --- | --- |",
            )
        )
        for path in variants:
            relative = path.relative_to(root / "examples" / layer).as_posix()
            layer_readme.append(
                f"| [{relative}]({relative}) | {examples[path]} |"
            )
        layer_readme.append("")
    return "\n".join(layer_readme).rstrip() + "\n"


def example_index(docs_dir: Path, layers: Iterable[str]) -> str:
    learn = [
        "# Examples",
        "",
        "Find an example by layer. Each page shows the code and its recorded output.",
        "",
    ]
    for label, items in example_sections(docs_dir, layers).items():
        learn.extend((f"## {label}", ""))
        learn.extend(index_links(items))
        learn.append("")

    if (docs_dir / "learn/examples/modular/index.md").is_file():
        learn.extend(
            (
                "## Modular and Boot",
                "",
                "- [Run two modules with Boot](modular/index.md)",
                "",
            )
        )

    return "\n".join(learn).rstrip() + "\n"
