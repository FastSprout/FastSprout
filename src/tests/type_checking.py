import json
import subprocess
import sys
from collections import Counter
from pathlib import Path


class TypeChecker:
    def __init__(self, name: str, directory: Path, python_version: str):
        self.name = name
        self.directory = directory
        self.python_version = python_version

    def arguments(self, case: Path) -> list[str]:
        if self.name == "mypy":
            config = self.directory / "mypy.ini"
            config.write_text(
                f"[mypy]\npython_version = {self.python_version}\n"
            )
            return [
                "--config-file",
                str(config),
                "--cache-dir",
                str(self.directory / ".mypy_cache"),
                "--output=json",
                str(case),
            ]
        config = self.directory / "pyrightconfig.json"
        config.write_text(
            json.dumps(
                {
                    "typeCheckingMode": "standard",
                    "pythonVersion": self.python_version,
                    "include": [case.name],
                }
            )
        )
        return [
            "--project",
            str(config),
            "--pythonpath",
            sys.executable,
            "--outputjson",
        ]

    def check(self, source: Path) -> None:
        """Check both valid code and diagnostics marked on invalid lines."""
        self.verify(source, self.run(source))

    def run(self, source: Path) -> subprocess.CompletedProcess[str]:
        case = self.directory / "client.py"
        case.write_text(source.read_text())
        return subprocess.run(
            [sys.executable, "-m", self.name, *self.arguments(case)],
            capture_output=True,
            text=True,
            check=False,
        )

    def verify(
        self, source: Path, result: subprocess.CompletedProcess[str]
    ) -> None:
        case = self.directory / "client.py"
        code = source.read_text()
        assert result.returncode in (0, 1), result.stdout + result.stderr
        if self.name == "mypy":
            diagnostics = [
                json.loads(line)
                for line in result.stdout.splitlines()
                if line.strip()
            ]
            positions = [
                (item["line"], item["code"])
                for item in diagnostics
                if item["severity"] == "error"
            ]
            marker = "; mypy: "
        else:
            diagnostics = json.loads(result.stdout)["generalDiagnostics"]
            positions = [
                (item["range"]["start"]["line"] + 1, item.get("rule"))
                for item in diagnostics
                if item["severity"] == "error"
            ]
            marker = "# error: "
        errors = [item for item in diagnostics if item["severity"] == "error"]
        assert all(Path(item["file"]) == case for item in errors), diagnostics
        expected: Counter[tuple[int, str]] = Counter()
        alternatives: dict[tuple[int, str], str] = {}
        for line_number, line in enumerate(code.splitlines(), 1):
            if marker not in line:
                continue
            for error in line.partition(marker)[2].split(";")[0].split(","):
                first, *equivalent = error.strip().split("|")
                expected[line_number, first] += 1
                alternatives.update(
                    ((line_number, code), first) for code in equivalent
                )
        actual = Counter(
            (line, alternatives.get((line, rule), rule))
            for line, rule in positions
        )
        assert actual == expected, diagnostics
