"""Development source paths remain usable across locations and symlinks."""

from pathlib import Path

import pytest

from fastsprout.boot.scaffold.context import module_context, source_path
from fastsprout.boot.scaffold.project import Layer


class TestSourcePath:
    def test_source_on_another_drive(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        source = tmp_path / "source"

        def different_drive(source: Path, destination: Path) -> str:
            raise ValueError("path is on another drive")

        monkeypatch.setattr(
            "fastsprout.boot.scaffold.context.os.path.relpath", different_drive
        )

        # when
        resolved = source_path(source, tmp_path / "destination")

        # then
        assert resolved == source.resolve().as_posix()

    def test_symlink_destination(self, tmp_path: Path) -> None:
        # given
        real = tmp_path / "real"
        real.mkdir()
        alias = tmp_path / "alias"
        alias.symlink_to(real, target_is_directory=True)
        source = tmp_path / "framework"

        # when
        relative = source_path(source, alias / "module")

        # then
        assert (real / "module" / relative).resolve() == source.resolve()


class TestPackageExtras:
    def test_extras_follow_the_selected_framework_package(
        self, tmp_path: Path
    ) -> None:
        # given
        source = tmp_path / "framework"
        source.mkdir()
        (source / "pyproject.toml").write_text(
            '[project]\nname="fastsprout"\nversion="0.2.0"\n'
            'requires-python=">=3.12,<3.15"\n'
            'classifiers=["Programming Language :: Python :: 3.13"]\n'
            "[project.optional-dependencies]\nmodular=[]\nactions=[]\n"
        )

        # when
        context = module_context(
            "example",
            "example",
            tmp_path / "example",
            docs=False,
            fastsprout_source=source,
            python="3.13",
            layers=(Layer.ACTIONS,),
            modules=(),
            dependencies=(),
            runtime_dependencies=(),
        )

        # then
        assert context["dependencies"] == ["fastsprout[modular]>=0.2.0,<1"]
        assert context["runtime_dependencies"] == [
            "fastsprout[actions]>=0.2.0,<1"
        ]
