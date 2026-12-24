from fastapi import HTTPException

import pytest
from entrypoints.admin.schemas.data_browser import CargoSanctionCreate
from services.crud.cargo import crud_cargo_sanctions
from shared.database import Database


@pytest.mark.asyncio
async def test_sanction_crud_rejects_duplicate_code(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        await crud_cargo_sanctions.create(
            session, CargoSanctionCreate(code="8504", sanctioned=True)
        )
        with pytest.raises(HTTPException) as duplicate:
            await crud_cargo_sanctions.create(
                session, CargoSanctionCreate(code="8504", sanctioned=False)
            )

    assert duplicate.value.status_code == 409
