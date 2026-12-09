from typing import Annotated

from fastapi import APIRouter, Depends

from entrypoints.user.dependencies.auth_context import AuthContext, get_auth_context
from entrypoints.user.schemas.get_points_responses import PointSynonymResponse
from services.point_synonyms.apply import load_search_synonyms
from shared.database import get_database
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/v3/points", tags=["v3", "points"])


@router.get("/synonyms", response_model=list[PointSynonymResponse])
async def point_synonyms(
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    db_session: Annotated[AsyncSession, Depends(get_database().session)],
):
    responses = [PointSynonymResponse.from_model(model) for model in await load_search_synonyms(db_session)]
    return [response for response in responses if response.origin]
