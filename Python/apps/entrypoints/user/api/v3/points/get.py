import datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from entrypoints.user.dependencies.auth_context import AuthContext, get_auth_context
from entrypoints.user.dependencies.points import parse_point_ids
from entrypoints.user.schemas.get_points_responses import (
    MergedPointsDataResponse,
    PointSynonymResponse,
)
from services.point_synonyms.apply import load_search_synonyms
from services.points.fetch import (
    fetch_departure_points,
    fetch_destination_points,
    fetch_truck_departure_points,
    fetch_truck_destination_points,
)
from services.points.merge import merge_points_by_synonyms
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


@router.get("/departures", response_model=MergedPointsDataResponse)
async def departure_points(
    date: datetime.date,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
):
    data, errors = await fetch_departure_points(date, is_demo=auth.is_demo)
    return {
        "errors": errors,
        "data": await merge_points_by_synonyms(data),
    }


@router.get("/destinations", response_model=MergedPointsDataResponse)
async def destination_points(
    date: datetime.date,
    departure_point_ids: Annotated[tuple[list[int], list[str]], Depends(parse_point_ids)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
):
    data, errors = await fetch_destination_points(date, departure_point_ids, is_demo=auth.is_demo)
    return {
        "errors": errors,
        "data": await merge_points_by_synonyms(data),
    }


@router.get("/truck-departures", response_model=MergedPointsDataResponse)
async def truck_departure_points(
    date: datetime.date,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
):
    data, errors = await fetch_truck_departure_points(date, is_demo=auth.is_demo)
    return {
        "errors": errors,
        "data": await merge_points_by_synonyms(data),
    }


@router.get("/truck-destinations", response_model=MergedPointsDataResponse)
async def truck_destination_points(
    date: datetime.date,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
):
    data, errors = await fetch_truck_destination_points(date, is_demo=auth.is_demo)
    return {
        "errors": errors,
        "data": await merge_points_by_synonyms(data),
    }
