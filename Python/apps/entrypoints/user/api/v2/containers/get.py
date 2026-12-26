from typing import Annotated

from fastapi import APIRouter, Depends

from entrypoints.user.dependencies.auth_context import AuthContext, get_auth_context
from entrypoints.user.schemas.get_containers_responses import ContainerCatalogResponse
from services.containers.fetch import fetch_containers
from shared.database import get_database
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/v2/containers", tags=["v2", "containers"])


@router.get("", response_model=list[ContainerCatalogResponse])
async def list_containers(
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    db_session: Annotated[AsyncSession, Depends(get_database().session)],
):
    return await fetch_containers(db_session)
