"""The target Python range and CI matrix share compatibility metadata."""

from pathlib import Path

import pytest
from packaging.specifiers import SpecifierSet

from fastsprout.boot.scaffold.python import FrameworkMetadata, PythonTarget
from fastsprout.core import FastSproutError


@pytest.fixture
def framework() -> FrameworkMetadata:
    return FrameworkMetadata.model_validate(
        {
            "version": "0.2.0",
            "requires-python": ">=3.12,<3.15",
            "classifiers": tuple(
                f"Programming Language :: Python :: {version}"
                for version in ("3", "3.12", "3.13", "3.14")
            ),
        }
    )


class TestPythonTarget:
    @pytest.mark.parametrize(
        ("requested", "versions"),
        [
            (None, ("3.12", "3.13", "3.14")),
            ("3.13", ("3.13",)),
            (">=3.13,<3.16", ("3.13", "3.14")),
            (">=3.12,!=3.13.*", ("3.12", "3.14")),
        ],
    )
    def test_range(
        self,
        framework: FrameworkMetadata,
        requested: str | None,
        versions: tuple[str, ...],
    ) -> None:
        # given
        supported = SpecifierSet(framework.requires_python)

        # when
        target = PythonTarget.resolve(requested, framework)

        # then
        assert target.versions == versions
        assert target.default in versions
        assert SpecifierSet(target.requires_python).is_subset(supported)

    @pytest.mark.parametrize("requested", ["3.11", ">=3.15", "not python"])
    def test_incompatible(
        self, framework: FrameworkMetadata, requested: str
    ) -> None:
        # given
        requirement = requested

        # when
        with pytest.raises(FastSproutError):
            PythonTarget.resolve(requirement, framework)

    def test_no_declared_minor(self, framework: FrameworkMetadata) -> None:
        # given
        framework.classifiers = ()

        # when
        with pytest.raises(FastSproutError, match="No declared"):
            PythonTarget.resolve(None, framework)

    def test_wrong_source(self, tmp_path: Path) -> None:
        # given
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname="other"\nversion="1"\nrequires-python=">=3.12"\nclassifiers=[]\n'
        )

        # when
        with pytest.raises(FastSproutError, match="fastsprout project"):
            FrameworkMetadata.load(tmp_path)
