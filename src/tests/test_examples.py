from pathlib import Path

import pytest
from markdown import markdown

from fastsprout.testing.core import given, then, when
from scripts.docs_nav import (
    replace_source_block,
    run_python_example,
    terminal_example,
)
from scripts.example_navigation import example_parts
from scripts.rest_example_names import on_page_markdown

ROOT = Path(__file__).resolve().parents[2]


def test_s3_chapter_keeps_its_number() -> None:
    source = Path("examples/data/04_s3/07_multipart_upload.py")
    assert example_parts(source) == ((4, "S3"), (7, "Multipart Upload"))


@pytest.mark.parametrize(
    "page", sorted((ROOT / "docs/learn/examples/interfaces/rest").rglob("*.md"))
)
def test_rest_example_page_shows_its_filename(page: Path) -> None:
    # given
    content = page.read_text(encoding="utf-8")
    source = next(
        line.removeprefix("<!-- example-source: ").removesuffix(" -->")
        for line in content.splitlines()
        if line.startswith("<!-- example-source: ")
    )

    # when
    rendered = on_page_markdown(content, page=page, config=None, files=None)

    # then
    assert f"## Source\n\n`{Path(source).name}`\n" in rendered


def test_non_rest_example_page_is_unchanged() -> None:
    # given
    content = "<!-- example-source: examples/core/example.py -->\n\n## Source\n"

    # when
    rendered = on_page_markdown(content, page=None, config=None, files=None)

    # then
    assert rendered == content


@pytest.mark.parametrize("fence", ["```", "`````"])
def test_example_source_keeps_nested_fences_in_code(
    tmp_path: Path, fence: str
) -> None:
    # given
    source = tmp_path / "example.py"
    source.write_text(
        '"""Instructions\n```bash\necho ok\n```\n````\n"""\n'
        "after_nested_fences = 7\n",
        encoding="utf-8",
    )
    page = f"{fence}python\nold source\n{fence}\n"

    # when
    page = replace_source_block(page, source, tmp_path)
    rendered = markdown(
        page,
        extensions=["pymdownx.superfences", "pymdownx.snippets"],
        extension_configs={
            "pymdownx.snippets": {
                "base_path": [str(tmp_path)],
                "check_paths": True,
            }
        },
    )

    # then
    assert rendered.count("<pre>") == 1
    assert "<p>" not in rendered
    assert "after_nested_fences" in rendered


@pytest.mark.parametrize(
    "relative_source",
    [
        pytest.param(
            example.relative_to(ROOT), id=example.relative_to(ROOT).as_posix()
        )
        for example in [
            *(
                path
                for path in sorted((ROOT / "examples").rglob("*.py"))
                if path.stem.partition("_")[0].isdigit()
                and path.read_text(encoding="utf-8").strip()
            ),
            *(
                path
                for path in sorted((ROOT / "docs_src").rglob("*.py"))
                if 'if __name__ == "__main__":'
                in path.read_text(encoding="utf-8")
            ),
        ]
    ],
)
class TestRunnableExamples:
    @given("a runnable example in the repository")
    def example(self, relative_source: Path) -> Path:
        return ROOT / relative_source

    @when("the documentation runner executes the example")
    def output(self, example: Path) -> str:
        return run_python_example(example, ROOT)

    @then("the example finishes successfully and produces output")
    def test_output(self, example: Path, output: str) -> None:
        assert output.strip()
        if terminal_example(example, ROOT):
            assert "Usage:" not in output
