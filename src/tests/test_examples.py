from pathlib import Path

import pytest
from markdown import markdown

from fastsprout.testing.core import given, then, when
from scripts.docs_nav import replace_source_block, run_python_example

ROOT = Path(__file__).resolve().parents[2]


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
    def test_output(self, output: str) -> None:
        assert output.strip()
