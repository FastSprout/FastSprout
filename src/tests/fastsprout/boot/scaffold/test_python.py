"""The target Python range and CI matrix share compatibility metadata."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from packaging.specifiers import SpecifierSet
from packaging.version import Version

from fastsprout.boot.scaffold import generate_module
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

    @pytest.mark.parametrize(
        "requested", ["3.14rc1", "3.14.dev1", "3.14.post1", "3.14+local"]
    )
    def test_exact_special_release(
        self, framework: FrameworkMetadata, requested: str
    ) -> None:
        # when
        target = PythonTarget.resolve(requested, framework)

        # then
        expected = SpecifierSet(f"=={requested}")
        actual = SpecifierSet(target.requires_python)
        assert target.versions == ("3.14",)
        assert actual.is_subset(expected)
        assert expected.is_subset(actual)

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

    def test_patch_range_is_used_locally_and_in_ci(
        self, tmp_path: Path
    ) -> None:
        # given
        version = Version(".".join(map(str, sys.version_info[:3])))
        minor = f"{version.major}.{version.minor}"
        project = generate_module(
            "example",
            tmp_path / "example",
            python=f"=={version}",
            lock=False,
            git=False,
        )
        github = (project / ".github/workflows/ci.yml").read_text()
        gitlab = (project / ".gitlab-ci.yml").read_text()
        github_requests = re.findall(r'python-version: "([^"]+)"', github)
        gitlab_request = re.search(r'export UV_PYTHON="([^"]+)"', gitlab)
        assert gitlab_request is not None
        assert len(github_requests) == 2
        # when
        environment = os.environ.copy()
        environment.pop("VIRTUAL_ENV", None)
        environment.pop("UV_PYTHON", None)
        environment["PATH"] = (
            str(Path(sys.executable).parent) + os.pathsep + environment["PATH"]
        )
        result = subprocess.run(
            [
                "uv",
                "python",
                "find",
                "--offline",
                "--no-python-downloads",
                "--show-version",
            ],
            cwd=project,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )

        # then
        request = (project / ".python-version").read_text().strip()
        assert Version(result.stdout.strip()) == version
        assert not SpecifierSet(request).contains(
            f"{minor}.{version.micro + 1}"
        )
        assert github_requests[0] == request
        assert (
            github_requests[1].replace("${{ matrix.python }}", minor) == request
        )
        assert (
            gitlab_request.group(1).replace("${PYTHON_VERSION}", minor)
            == request
        )
