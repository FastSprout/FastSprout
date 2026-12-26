"""Constants used by development checks."""

from pathlib import Path

__all__ = [
    "DTO_BASE",
    "ENTITY_BASE",
    "EVENT_BASE",
    "MIN_RELATED_MODULES",
    "NON_SCHEMA_BASES",
    "PROJECT_ROOT",
    "PROTOCOL_BASES",
    "SCHEMA_BASE",
]

MIN_RELATED_MODULES = 3
PROJECT_ROOT = Path.cwd().resolve()
PROTOCOL_BASES = {"typing.Protocol", "typing_extensions.Protocol"}
SCHEMA_BASE = "fastsprout.core.schema.BaseSchema"
ENTITY_BASE = "fastsprout.data.entity.Entitieable"
EVENT_BASE = "fastsprout.core.event.Event"
DTO_BASE = "fastsprout.core.dto.base.DTO"
NON_SCHEMA_BASES = {
    DTO_BASE,
    EVENT_BASE,
    "fastsprout.actions.service.datas.types.Page",
}
