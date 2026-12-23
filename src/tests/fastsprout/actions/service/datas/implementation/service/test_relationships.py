import pytest

from fastsprout.actions import DataS
from fastsprout.data import DataR

from ...common import LeagueEntity, TeamEntity, TeamRecordEntity, loaded_query


class TestRelationships:
    @pytest.mark.parametrize("chunk_size", [1, 2, 3])
    async def test_bulk_create_preserves_shared_relations(
        self, team_records: DataS[TeamRecordEntity], chunk_size: int
    ) -> None:
        # given
        team_records.chunk_size = chunk_size
        league = LeagueEntity(name="World")
        team = TeamEntity(name="Justice LeagueEntity", league=league)
        entities = [
            TeamRecordEntity(name="Batman", team=team),
            TeamRecordEntity(name="Robin", team=team),
            TeamRecordEntity(
                name="Katana", team=TeamEntity(name="Outsiders", league=league)
            ),
        ]
        # when
        created = await team_records.bulk_create(entities).to_list()
        found = [
            await team_records.get(loaded_query(TeamRecordEntity, row.id))
            for row in created
        ]
        # then
        assert [row.name for row in created] == [row.name for row in entities]
        assert await DataS(TeamEntity).count() == 2
        assert await DataS(LeagueEntity).count() == 1
        for record in found:
            assert record is not None
            assert record.team is not None
            assert record.team.league is not None
            assert record.team.league.id == league.id

    async def test_create_preserves_native_related_entities(
        self, team_records: DataS[TeamRecordEntity]
    ) -> None:
        # given
        entity = TeamRecordEntity(
            name="Batman",
            team=TeamEntity(
                name="Justice LeagueEntity", league=LeagueEntity(name="World")
            ),
        )
        # when
        created = await team_records.create(entity)
        loaded = await team_records.get(
            loaded_query(TeamRecordEntity, created.id)
        )
        # then
        assert loaded is not None
        assert type(loaded.team) is TeamEntity
        assert loaded.team.league is not None
        assert type(loaded.team.league) is LeagueEntity
        assert loaded.team.league.name == "World"

    @pytest.mark.parametrize("operation", ["update", "patch", "partial_update"])
    async def test_update_persists_deep_relationship_changes(
        self, team_records: DataS[TeamRecordEntity], operation: str
    ) -> None:
        # given
        created = await team_records.create(
            TeamRecordEntity(
                name="Batman",
                team=TeamEntity(
                    name="Justice LeagueEntity",
                    league=LeagueEntity(name="World"),
                ),
            )
        )
        query = loaded_query(TeamRecordEntity, created.id)
        loaded = await team_records.get(query)
        assert loaded is not None
        assert loaded.team is not None
        assert loaded.team.league is not None
        loaded.name = "Robin"
        loaded.team.name = "Outsiders"
        loaded.team.league.name = "International"
        # when
        if operation == "patch":
            await team_records.patch(loaded.id, loaded)
        elif operation == "partial_update":
            await team_records.update(loaded.id, loaded, partial=True)
        else:
            await team_records.update(loaded)
        found = await team_records.get(query)
        # then
        assert found is not None
        assert found.name == "Robin"
        assert found.team is not None
        assert found.team.name == "Outsiders"
        assert found.team.league is not None
        assert found.team.league.name == "International"

    @pytest.mark.parametrize("clear", [False, True])
    async def test_replace_or_clear_relationship(
        self, team_records: DataS[TeamRecordEntity], clear: bool
    ) -> None:
        # given
        created = await team_records.create(
            TeamRecordEntity(
                name="Batman", team=TeamEntity(name="Justice LeagueEntity")
            )
        )
        teams = DataS(TeamEntity)
        replacement = await teams.create(TeamEntity(name="Outsiders"))
        query = loaded_query(TeamRecordEntity, created.id)
        loaded = await team_records.get(query)
        assert loaded is not None
        loaded.team = None if clear else replacement
        # when
        await team_records.update(loaded)
        found = await team_records.get(query)
        # then
        assert found is not None
        if clear:
            assert found.team is None
        else:
            assert found.team is not None
            assert found.team.id == replacement.id
        assert await teams.exists(replacement.id)

    async def test_rollback_reverts_parent_and_related_changes(
        self, team_records: DataS[TeamRecordEntity]
    ) -> None:
        # given
        created = await team_records.create(
            TeamRecordEntity(
                name="Batman", team=TeamEntity(name="Justice LeagueEntity")
            )
        )
        query = loaded_query(TeamRecordEntity, created.id)
        # when
        with pytest.raises(ValueError, match="abort"):
            async with DataR() as datar:
                loaded = await team_records.get(query, datar=datar)
                assert loaded is not None
                assert loaded.team is not None
                loaded.name = "Robin"
                loaded.team.name = "Outsiders"
                await team_records.update(loaded, datar=datar)
                raise ValueError("abort")
        found = await team_records.get(query)
        # then
        assert found is not None
        assert found.name == "Batman"
        assert found.team is not None
        assert found.team.name == "Justice LeagueEntity"

    async def test_backend_update_does_not_insert_missing_parent(
        self, team_records: DataS[TeamRecordEntity]
    ) -> None:
        # given
        missing = team_records.entity(name="Batman")
        # then
        async with DataR() as datar:
            with pytest.raises(LookupError, match="No TeamRecordEntity"):
                await datar.ability(TeamRecordEntity).update(missing)
        assert not await team_records.exists(missing.id)
