"""Build downloadable examples and render documentation pages."""

import os
import re
import shlex
import subprocess
import sys
import tomllib
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from zipfile import ZIP_DEFLATED, ZipFile

from mkdocs.structure.files import File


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
    command = terminal_example(source, root)
    return [sys.executable, str(source), *shlex.split(command)[2:]]


def terminal_example(source: Path, root: Path) -> str:
    if not source.is_relative_to(root / "examples/interfaces"):
        return ""
    match = re.search(
        r"^Run: (python [\w-]+\.py .+)$",
        source.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    return match[1] if match else ""


def network_setup(extra: str) -> list[str]:
    if extra == "mcp":
        return [
            "Install `fastsprout[mcp,testing]` and run the file with Python.",
            "",
        ]
    return [
        "Save the source as `prices.py`. Run the action directly or start the server.",
        "",
        "```bash",
        f"pip install 'fastsprout[{extra}]'",
        "python prices.py",
        *(
            ["fastsprout boot generate grpc --application prices:boot"]
            if extra == "grpc"
            else []
        ),
        "fastsprout boot run --application prices:boot",
        "```",
        "",
        "Open `http://127.0.0.1:8000/web/`."
        if extra == "web"
        else "Inspect `generated/grpc/prices_v0.proto` or run `grpcurl -plaintext 127.0.0.1:50051 list`.",
        "",
    ]


def example_setup(
    layer: str, example: Path, page: Path, root: Path
) -> list[str]:
    setup = []
    if layer in {"interfaces/grpc", "interfaces/web", "interfaces/mcp"}:
        return network_setup(layer.split("/")[-1])
    if layer == "interfaces/rest":
        guide = Path(os.path.relpath(root / "docs/guide/rest.md", page.parent))
        setup = [f"[Run this example]({guide.as_posix()}#run-an-example).", ""]
    if command := terminal_example(example, root):
        filename = command.split()[1]
        setup = [f"Save the source as `{filename}`.", "", "```bash"]
        if layer == "interfaces/cli":
            setup.append("pip install 'fastsprout[cli]'")
        setup.extend([command, "```", ""])
    return setup


def execute_example(
    source: Path, root: Path, testing: bool
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    source_path = str(root / "src")
    if previous_path := environment.get("PYTHONPATH"):
        source_path += os.pathsep + previous_path
    environment["PYTHONPATH"] = source_path
    file_example = source.parent in {
        root / "examples/data/03_dataf",
        root / "examples/data/04_s3",
    }
    if file_example:
        environment["FILES_BUCKET"] = ""
        environment = {
            key: value
            for key, value in environment.items()
            if not key.upper().startswith(("CATALOG_STORAGE", "ORDERS_STORAGE"))
        }

    def execute(cwd: str | Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            example_command(source, root),
            cwd=cwd,
            env=environment,
            capture_output=True,
            text=True,
            timeout=120 if testing else 30,
            check=False,
        )

    if file_example:
        with TemporaryDirectory() as directory:
            return execute(directory)
    return execute(root)


def run_python_example(source: Path, root: Path) -> str:
    testing = source.is_relative_to(root / "examples/testing")
    run = execute_example(source, root, testing)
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
