"""Add generated example pages to the Examples navigation."""

import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterable
from html import escape
from io import BytesIO
from itertools import groupby, takewhile
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from zipfile import ZIP_DEFLATED, ZipFile

from mkdocs.structure.files import File

TITLE_WORDS = {
    "api": "API",
    "crud": "CRUD",
    "datar": "DataR",
    "dto": "DTO",
    "orm": "ORM",
    "pyd": "Pydantic",
    "rest": "REST",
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
        name for name in path.parts[:-1] if re.fullmatch(r"\d+_[a-z_]+", name)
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
    layers = ("core", "actions", "data", "events", "interfaces/rest", "testing")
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


def on_files(files, config):
    root = Path(config["config_file_path"]).parent
    example = root / "examples"
    bundle = BytesIO()
    with TemporaryDirectory(prefix="fastsprout-example-") as directory:
        for project in (
            root,
            example / "modular/module_service_a",
            example / "modular/module_service_b",
        ):
            subprocess.run(
                [
                    "uv",
                    "build",
                    "--no-sources",
                    "--wheel",
                    "--out-dir",
                    directory,
                    str(project),
                ],
                check=True,
            )
        wheels = sorted(Path(directory).glob("*.whl"))
        if len(wheels) != 3:
            raise RuntimeError(
                "Expected wheels for FastSprout and both example modules"
            )
        with ZipFile(bundle, "w", ZIP_DEFLATED) as archive:
            archive.write(example / "boot/local.py", "local.py")
            for wheel in wheels:
                archive.write(wheel, f"wheelhouse/{wheel.name}")
    files.append(
        File.generated(
            config, "assets/modular-example.zip", content=bundle.getvalue()
        )
    )
    return files


def example_source(markdown: str, root: Path) -> Path:
    sources = re.findall(
        r"^<!-- example-source: ([^>]+\.py) -->$", markdown, flags=re.M
    )
    if len(sources) != 1:
        raise ValueError(
            "Example output needs exactly one Python source snippet"
        )
    source = (root / sources[0]).resolve()
    if not source.is_relative_to(root.resolve()):
        raise ValueError(f"Example source escapes the repository: {source}")
    return source


def example_command(source: Path, root: Path) -> list[str]:
    if source.is_relative_to(root / "docs_src"):
        module = ".".join(source.relative_to(root).with_suffix("").parts)
        return [sys.executable, "-m", module]
    if source.is_relative_to(root / "examples/testing"):
        return [
            sys.executable,
            "-m",
            "pytest",
            str(source),
            "-p",
            "fastsprout.testing.core.plugin",
            "-m",
            "not integration",
            "-qq",
            "--no-header",
            "--disable-warnings",
            "-o",
            "addopts=",
            "-o",
            "verbosity_test_cases=1",
        ]
    return [sys.executable, str(source)]


def run_python_example(source: Path, root: Path) -> str:
    environment = os.environ.copy()
    source_path = str(root / "src")
    if previous_path := environment.get("PYTHONPATH"):
        source_path += os.pathsep + previous_path
    environment["PYTHONPATH"] = source_path
    testing = source.is_relative_to(root / "examples/testing")
    run = subprocess.run(
        example_command(source, root),
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if run.returncode not in ((0, 5) if testing else (0,)):
        raise RuntimeError(
            f"{source.relative_to(root)} failed with exit code {run.returncode}:\n"
            f"{run.stderr}"
        )
    output = (
        "No tests selected by -m 'not integration'."
        if testing and run.returncode == 5
        else run.stdout.rstrip("\n")
    )
    if not output:
        raise ValueError(f"{source.relative_to(root)} did not print a result")
    return "\n".join(line.rstrip() for line in output.splitlines())


def replace_result_block(markdown: str, output: str) -> str:
    section = re.search(
        r"(?ms)^## Result[ \t]*\n(?P<body>.*?)(?=^## |\Z)", markdown
    )
    if section is None:
        raise ValueError("Example page is missing a Result section")
    body = section.group("body")
    block = f"```text\n{output}\n```"
    existing = re.search(r"(?ms)^```text\n.*?^```[ \t]*$", body)
    if existing:
        updated = body[: existing.start()] + block + body[existing.end() :]
    else:
        ending = "\n\n" if section.end("body") < len(markdown) else "\n"
        updated = body.rstrip() + "\n\n" + block + ending
    if section.end("body") == len(markdown):
        updated = updated.rstrip() + "\n"
    return (
        markdown[: section.start("body")]
        + updated
        + markdown[section.end("body") :]
    )


def source_fence(source: Path) -> str:
    runs = re.findall(r"`+", source.read_text(encoding="utf-8"))
    return "`" * max(3, max(map(len, runs), default=0) + 1)


def replace_source_block(markdown: str, source: Path, root: Path) -> str:
    block = re.search(
        r"(?ms)^(?P<fence>`{3,})(?:python|\{\.python\})\n.*?^(?P=fence)[ \t]*$",
        markdown,
    )
    if block is None:
        raise ValueError(f"Missing Python code block for {source}")
    fence = source_fence(source)
    replacement = f'{fence}{{.python}}\n--8<-- "{source.relative_to(root).as_posix()}"\n{fence}'
    return markdown[: block.start()] + replacement + markdown[block.end() :]


def render_example_output(markdown: str, root: Path) -> str:
    if (
        "<!-- example-source:" not in markdown
        or os.environ.get("DOCS_RUN_EXAMPLES") == "0"
    ):
        return markdown
    source = example_source(markdown, root)
    output = run_python_example(source, root)
    updated = replace_source_block(markdown, source, root)
    return replace_result_block(updated, output)


def static_project_badges(content: str, project: dict) -> str:
    fields = {
        "version": "version",
        "python": "requires-python",
        "license": "license",
    }

    def replace(match: re.Match[str]) -> str:
        label = match[2]
        query = urlencode(
            {
                "label": label,
                "message": project[fields[label]],
                "color": "blue",
            }
        )
        return "https://img.shields.io/static/v1?" + (
            escape(query) if match[1] == "&amp;" else query
        )

    return re.sub(
        r'https://img\.shields\.io/badge/dynamic/toml\?[^"\s]+?(&amp;|&)label=(version|python|license)(?=["\s)]|$)',
        replace,
        content,
    )


def on_page_markdown(markdown, page, config, files):
    root = Path(config["config_file_path"]).parent
    if page.is_homepage:
        project = tomllib.loads((root / "pyproject.toml").read_text())[
            "project"
        ]
        markdown = static_project_badges(markdown, project)
    return render_example_output(markdown, root)
