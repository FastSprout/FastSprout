"""Stream code review findings into a command history or a pipeline.

Install `fastsprout[tui]`.
Run `python review.py` and enter `/review --code 'print(token)'`.
The example checks Python text locally without executing it or calling a model.

Run: python review.py review --code 'print(token)'
"""

from typing import AsyncIterator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, PydanticField
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.common import Console
from fastsprout.interfaces.tui import TUI, Input, Text, TUIApp
from fastsprout.modular import Module


class ReviewSchema(BaseSchema):
    code: str


class FindingSchema(BaseSchema):
    location: str
    message: str
    snippet: str | None = PydanticField(default=None, exclude=True)


@cli
async def review(request: ReviewSchema) -> AsyncIterator[FindingSchema]:
    """Check a snippet for debugging calls before committing."""
    found = False
    for number, line in enumerate(request.code.splitlines(), start=1):
        if line.lstrip().startswith(("print(", "breakpoint(")):
            found = True
            yield FindingSchema(
                location=f"Line {number}",
                message="Check for leftover debugging code.",
                snippet=line.strip(),
            )
    if not found:
        yield FindingSchema(
            location="Snippet",
            message="No debugging calls found.",
            snippet=request.code,
        )


@cli
async def rules() -> list[FindingSchema]:
    """List the checks available in this session."""
    return [
        FindingSchema(
            location="print()", message="Check for unexpected console output."
        ),
        FindingSchema(
            location="breakpoint()", message="Remove interactive debugging."
        ),
    ]


class ReviewApp(TUIApp):
    TITLE = "Code review"
    CSS = """
    Screen, #history, #commands { background: #111317; color: #e3e5ea; }
    Header, Footer { display: none; }
    #history { padding: 1 0; scrollbar-size: 1 1; }
    #prompt, #prompt:focus {
        background: #111317; border: none; padding: 0 1; height: 3;
        border-top: solid #59616c; border-bottom: solid #59616c; margin: 0;
    }
    #prompt > .input--placeholder { color: #adb7c5; }
    #status { dock: bottom; color: #adb7c5; margin: 0 1; }
    """

    def on_ready(self) -> None:
        self.history.clear()
        self.history.write(
            Text.assemble(
                ("  >_  Code review", "bold"),
                ("   Python / local checks", "#a9b5c6"),
            )
        )
        self.history.write(
            "      /rules lists the checks. Code is never executed.\n"
        )
        self.prompt.placeholder = "Paste Python here or type / for commands"
        self.status.update(
            "Enter Review    / Commands    Ctrl+L Clear    Ctrl+Q Quit"
        )

    def on_input_changed(self, event: Input.Changed) -> None:
        if not event.value.startswith("/"):
            event.prevent_default()
            self.menu.display = False

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.value.strip() and not event.value.startswith("/"):
            event.prevent_default()
            self.submit(self.commands["/review"], {"code": event.value}, True)

    def select_command(self, index: int) -> None:
        if self.matches[index] == "/review" and " --" not in self.prompt.value:
            self.prompt.value = ""
            self.prompt.placeholder = "Paste Python, then press Enter to review"
            self.status.update("Review    Enter Submit    Esc Cancel")
            return
        super().select_command(index)

    def render_result(self, value: object) -> Text:
        result = Text()
        if isinstance(value, list):
            for rule in (
                item for item in value if isinstance(item, FindingSchema)
            ):
                result.append(f"  {rule.location:<16}", style="bold #b6c8ff")
                result.append(rule.message + "\n")
        elif isinstance(value, FindingSchema):
            result.append("  >  ", style="bold #a6b9ff")
            result.append((value.snippet or "") + "\n", style="bold")
            if value.location == "Snippet":
                result.append("  PASS  ", style="bold #8ce2bf")
            else:
                result.append(f"  {value.location}  ", style="bold #ffc477")
            result.append(value.message + "\n")
        return result


console = Console(CLI(), TUI(app=ReviewApp))
console.include(Module.from_namespace(__name__))
boot = Boot(console)


if __name__ == "__main__":
    boot.launch()
