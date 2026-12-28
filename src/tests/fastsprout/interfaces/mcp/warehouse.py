"""An independent module selected for REST only."""

from fastsprout.core import BaseSchema
from fastsprout.interfaces.mcp import mcp
from fastsprout.interfaces.rest import rest


class CountSchema(BaseSchema):
    count: int


@rest.query
@mcp
async def count() -> CountSchema:
    return CountSchema(count=42)
