"""Exercise image widgets and command history without terminal graphics."""

from collections.abc import AsyncIterator
from pathlib import Path

from fastsprout.interfaces.common import BoundAction
from fastsprout.interfaces.common.implementation.views import ViewActions
from fastsprout.interfaces.tui import (
    TUI,
    ComposeResult,
    Image,
    ImageSchema,
    TUIApp,
    View,
    tui,
)

PALETTE = b"P3\n2 1\n255\n255 0 0  0 0 255"


async def test_image_view(tmp_path: Path) -> None:
    path = tmp_path / "palette.ppm"
    path.write_bytes(PALETTE)

    class Gallery(View):
        def compose(self) -> ComposeResult:
            yield Image(path, id="preview")

    app = TUI(Gallery).build(ViewActions((), {}, lambda _: ()))
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.query_one("#preview").size.area > 0


async def test_image_history() -> None:
    async def frames() -> AsyncIterator[ImageSchema]:
        yield ImageSchema(data=PALETTE, alt="Second")

    app = TUIApp([])
    async with app.run_test():
        await app.show_result(ImageSchema(data=PALETTE, alt="[red]First"))
        await app.show_result(frames())
        lines = [line.text for line in app.history.lines]
        for label in ("[red]First", "Second"):
            assert lines[lines.index(label) + 1].startswith("\u2580")


async def test_broken_image_preserves_prompt() -> None:
    async def broken() -> ImageSchema:
        return ImageSchema(data=b"invalid", alt="Cover")

    app = TUIApp([BoundAction(broken, "broken", (), (tui,))])
    async with app.run_test() as pilot:
        app.prompt.value = "/broken"
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert "Cannot display image: Cover" in app.history.lines[-1].text
        assert app.prompt.has_focus
        await app.show_result("cover.png")
        assert "cover.png" in app.history.lines[-1].text
