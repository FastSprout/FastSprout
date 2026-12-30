"""Publish the latest docs landing page at the site root."""

import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from mkdocs.config import load_config
from packaging.version import Version

from .llms_full import SITE_URL, absolute_links

ROOT = Path(__file__).resolve().parents[1]
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"


def write_landing(output: Path) -> None:
    landing = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0; url=latest/">'
        '<link rel="canonical" href="latest/">'
        '<link rel="alternate" type="text/markdown" href="/index.md">'
        '<link rel="describedby" href="/llms.txt">'
        "<title>FastSprout</title></head>"
        '<body><a href="latest/">Open documentation</a></body></html>\n'
    )
    (output / "index.html").write_text(landing, encoding="utf-8")

    markdown = absolute_links(
        (output / "latest" / "index.md").read_text(encoding="utf-8"),
        f"{SITE_URL}/latest/index.md",
    )
    markdown = markdown.replace(
        'src="assets/', f'src="{SITE_URL}/latest/assets/'
    )
    (output / "index.md").write_text(markdown, encoding="utf-8")


def write_latest(output: Path, latest: str, *, gitlab_pages: bool) -> None:
    source = output / latest
    alias = output / "latest"
    if gitlab_pages:
        alias.mkdir()
        (output / "_redirects").write_text(
            f"/latest /{latest}/ 302\n/latest/* /{latest}/:splat 302\n",
            encoding="utf-8",
        )
        shutil.copyfile(source / "index.md", alias / "index.md")
    else:
        shutil.copytree(source, alias)
    for name in ("llms.txt", "llms-full.txt"):
        (alias / name).write_text(
            (source / name)
            .read_text(encoding="utf-8")
            .replace(f"{SITE_URL}/{latest}/", f"{SITE_URL}/latest/"),
            encoding="utf-8",
        )
    shutil.copyfile(alias / "llms-full.txt", output / "llms-full.txt")


def write_index(
    output: Path,
    releases: list[tuple[Version, str, str]],
    *,
    gitlab_pages: bool = False,
) -> None:
    latest = releases[0][1] if releases else "dev"
    versions = [
        {
            "version": version,
            "title": version,
            "aliases": ["latest"] if index == 0 else [],
        }
        for index, (_, version, _) in enumerate(releases)
    ]
    versions.append(
        {
            "version": "dev",
            "title": "dev",
            "aliases": ["latest"] if not releases else [],
        }
    )
    write_latest(output, latest, gitlab_pages=gitlab_pages)
    (output / "versions.json").write_text(
        json.dumps(versions, indent=2) + "\n", encoding="utf-8"
    )
    write_landing(output)
    for verification in (ROOT / "assets").glob("google*.html"):
        expected = f"google-site-verification: {verification.name}"
        if verification.read_text(encoding="utf-8").strip() != expected:
            raise ValueError(
                f"Invalid Google verification file: {verification}"
            )
        shutil.copyfile(verification, output / verification.name)

    config = load_config(config_file=str(ROOT / "mkdocs.yml"))
    llms = [
        "# FastSprout",
        "",
        f"> {config['site_description']}",
        "",
        "## Documentation versions",
        "",
        f"- [Latest documentation]({SITE_URL}/latest/llms.txt)",
        f"- [Development documentation]({SITE_URL}/dev/llms.txt)",
    ]
    llms.extend(
        f"- [{version}]({SITE_URL}/{version}/llms.txt)"
        for _, version, _ in releases
    )
    (output / "llms.txt").write_text("\n".join(llms) + "\n", encoding="utf-8")

    ET.register_namespace("", SITEMAP_NS)
    index = ET.Element(f"{{{SITEMAP_NS}}}sitemapindex")
    for slug in [*(version for _, version, _ in releases), "dev"]:
        entry = ET.SubElement(index, f"{{{SITEMAP_NS}}}sitemap")
        ET.SubElement(
            entry, f"{{{SITEMAP_NS}}}loc"
        ).text = f"{SITE_URL}/{slug}/sitemap.xml"
    ET.indent(index)
    ET.ElementTree(index).write(
        output / "sitemap.xml", encoding="utf-8", xml_declaration=True
    )
    (output / "robots.txt").write_text(
        f"Sitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8"
    )
