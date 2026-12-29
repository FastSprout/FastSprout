"""Resolve a service's file root from the active module."""

import asyncio

from fastsprout.actions import Service, action
from fastsprout.core import BaseSchema
from fastsprout.data.files import DataF
from fastsprout.modular import BaseSettings, Facade, Module


class Settings(BaseSettings):
    root: str


class NoteSchema(BaseSchema):
    text: str


class NotesService(Service):
    files: DataF = DataF.local(Settings)

    @action
    async def save(self, note: NoteSchema) -> None:
        await self.files.write_bytes("note.txt", note.text.encode())


class Notes(Facade):
    notes: NotesService


async def main() -> None:
    settings = Settings(root="storage")
    async with Module(Notes, settings) as module:
        await module.notes.save(NoteSchema(text="Shopping list"))
    async with DataF.local(settings.root) as files:
        print((await files.read_bytes("note.txt")).decode())


if __name__ == "__main__":
    asyncio.run(main())
