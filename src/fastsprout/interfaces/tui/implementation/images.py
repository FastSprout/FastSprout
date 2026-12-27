"""Image widgets and scrollable previews for terminal sessions."""

from io import BytesIO

from rich.console import Group
from rich.text import Text
from textual_image.renderable import HalfcellImage
from textual_image.widget import Image

from fastsprout.core import BaseSchema, FastSproutError

__all__ = ["Image", "ImageSchema"]


class ImageSchema(BaseSchema):
    """Encoded image bytes and a text description for the terminal history."""

    data: bytes
    alt: str

    def __rich__(self) -> Group:
        try:
            image = HalfcellImage(
                BytesIO(self.data), width="auto", height="auto"
            )
        except (OSError, ValueError) as error:
            raise FastSproutError(
                f"Cannot display image: {self.alt}"
            ) from error
        return Group(Text(self.alt), image)
