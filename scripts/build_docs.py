"""Build every documented package release into one GitLab Pages artifact."""

import argparse
import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

from mkdocs.commands.build import build as mkdocs_build
from mkdocs.config import load_config
from packaging.version import Version

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.docs_landing import ROOT, write_index
from scripts.docs_nav import render_example_output, static_project_badges
from scripts.llms_full import SITE_URL, page_url, write_full


def git(*args: str, cwd: Path = ROOT) -> bytes:
    return subprocess.check_output(["git", *args], cwd=cwd)


def package_version(ref: str) -> str | None:
    try:
        raw = git("show", f"{ref}:pyproject.toml")
    except subprocess.CalledProcessError:
        return None
    project = tomllib.loads(raw.decode())["project"]
    if project.get("name") != "fastsprout":
        return None
    return project["version"]


def release_refs() -> list[tuple[Version, str, str]]:
    releases = []
    for tag in git("tag", "--list").decode().splitlines():
        version = package_version(tag)
        if version is None or tag not in {version, f"v{version}"}:
            continue
        try:
            parsed = Version(version)
            git("cat-file", "-e", f"{tag}:mkdocs.yml")
        except (ValueError, subprocess.CalledProcessError):
            continue
        releases.append((parsed, version, tag))
    return sorted(releases, reverse=True)


def snapshot(ref: str, destination: Path) -> None:
    archive = git("archive", "--format=tar", ref)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(destination, filter="data")


def build(
    source: Path, destination: Path, slug: str, *, mirror_badges: bool = True
) -> None:
    previous_dir = Path.cwd()
    try:
        os.chdir(source)
        config = load_config(
            config_file=str(source / "mkdocs.yml"),
            site_url=f"{SITE_URL}/{slug}/",
            site_dir=str(destination),
        )
        if "material/privacy" not in config.plugins:
            publishing = load_config(config_file=str(ROOT / "mkdocs.yml"))
            config.plugins["material/privacy"] = publishing.plugins[
                "material/privacy"
            ]
        privacy = config.plugins["material/privacy"]
        if not mirror_badges:
            privacy.config["assets"] = False
        project = tomllib.loads((source / "pyproject.toml").read_text())[
            "project"
        ]
        config["extra"]["package_version"] = project["version"]
        config.plugins.on_startup(command="build", dirty=False)
        try:
            try:
                mkdocs_build(config)
            finally:
                config.plugins.on_shutdown()
        except FileNotFoundError as error:
            cache = Path(privacy.config["cache_dir"]).resolve()
            if (
                not mirror_badges
                or not error.filename
                or not Path(error.filename).is_relative_to(cache)
            ):
                raise
            logging.warning(
                "%s: badge mirror unavailable, using direct badge URLs", slug
            )
            build(source, destination, slug, mirror_badges=False)
            return
        homepage = destination / "index.html"
        rendered = homepage.read_text(encoding="utf-8")
        homepage.write_text(
            static_project_badges(rendered, project), encoding="utf-8"
        )
        write_markdown_and_llms(source, destination, slug, config, project)
    finally:
        os.chdir(previous_dir)


def read_snippet(source: Path, reference: str) -> str:
    path, separator, section = reference.partition(":")
    snippet = (source / path).resolve()
    if not snippet.is_relative_to(source.resolve()):
        raise ValueError(f"Snippet escapes source tree: {snippet}")
    content = snippet.read_text(encoding="utf-8")
    if separator:
        marker = re.escape(section)
        match = re.search(
            rf"^[^\n]*--8<-- \[start:{marker}\][^\n]*\n(.*?)"
            rf"^[^\n]*--8<-- \[end:{marker}\][^\n]*$",
            content,
            re.MULTILINE | re.DOTALL,
        )
        if match is None:
            raise ValueError(
                f"Snippet section {section!r} missing in {snippet}"
            )
        return match.group(1).rstrip()
    return content.rstrip()


def copy_markdown(
    source: Path, destination: Path, project: dict
) -> list[tuple[Path, str]]:
    pages = []
    for markdown in sorted((source / "docs").rglob("*.md")):
        if markdown.name == "AGENTS.md":
            continue
        relative = markdown.relative_to(source / "docs")
        content = render_example_output(
            static_project_badges(
                markdown.read_text(encoding="utf-8"), project
            ),
            source,
        )

        def include_source(match: re.Match[str]) -> str:
            return read_snippet(source, match.group(1))

        content = re.sub(
            r'^--8<-- "([^"]+)"$', include_source, content, flags=re.M
        )
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        title = next(
            (
                line[2:].split(" {", 1)[0]
                for line in content.splitlines()
                if line.startswith("# ")
            ),
            relative.stem.replace("-", " ").title(),
        )
        pages.append((relative, title))
    return pages


def write_llms(
    destination: Path, slug: str, config, pages: list[tuple[Path, str]]
) -> None:
    lines = [
        f"# {config['site_name']}",
        "",
        f"> {config['site_description']}",
        "",
        "## Documentation",
        "",
    ]
    for relative, title in pages:
        if (
            relative.parts[:2] != ("learn", "examples")
            or relative.name == "index.md"
        ):
            lines.append(f"- [{title}]({page_url(relative, slug)})")
    examples = [
        (relative, title)
        for relative, title in pages
        if relative.parts[:2] == ("learn", "examples")
        and relative.name != "index.md"
    ]
    if examples:
        examples.sort(
            key=lambda item: (
                item[0].parts[2],
                int(item[0].stem.partition("-")[0]),
                item[0].stem,
            )
        )
        lines.extend(("", "## Examples", ""))
        lines.extend(
            f"- [{title}]({SITE_URL}/{slug}/{relative.as_posix()})"
            for relative, title in examples
        )
    (destination / "llms.txt").write_text(
        "\n".join(lines).rstrip() + "\n", encoding="utf-8"
    )


def write_markdown_and_llms(
    source: Path, destination: Path, slug: str, config, project: dict
) -> None:
    pages = copy_markdown(source, destination, project)
    (destination / "navigation.json").write_text(
        json.dumps(config["nav"], indent=2) + "\n", encoding="utf-8"
    )
    write_llms(destination, slug, config, pages)
    write_full(
        destination,
        slug,
        config["site_name"],
        config["site_description"],
        pages,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("public"))
    parser.add_argument(
        "--dev-ref",
        help="Git ref for dev docs; defaults to the current working tree",
    )
    args = parser.parse_args()
    output = args.output.resolve()
    if output == ROOT or (ROOT in output.parents and output != ROOT / "public"):
        parser.error("The output path must not replace the source tree")
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    releases = release_refs()
    with tempfile.TemporaryDirectory(prefix="fastsprout-docs-") as temp:
        temp_dir = Path(temp).resolve()
        for _, version, tag in releases:
            source = temp_dir / f"release-{version}"
            source.mkdir()
            snapshot(tag, source)
            build(source, output / version, version)

        dev_source = ROOT
        if args.dev_ref:
            dev_source = temp_dir / "dev"
            dev_source.mkdir()
            snapshot(args.dev_ref, dev_source)
        build(dev_source, output / "dev", "dev")

    write_index(output, releases, gitlab_pages=os.getenv("GITLAB_CI") == "true")


if __name__ == "__main__":
    main()
