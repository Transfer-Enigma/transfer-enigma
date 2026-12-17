import datetime
from typing import Annotated

from fastapi import APIRouter
from fastapi.params import Depends

from entrypoints.user.dependencies.auth_context import AuthContext, get_auth_context
from entrypoints.user.dependencies.points import parse_point_ids
from entrypoints.user.schemas.get_points_responses import PointsDataResponse
from services.points.fetch import (
    fetch_departure_points,
    fetch_destination_points,
    fetch_truck_departure_points,
    fetch_truck_destination_points,
)

router = APIRouter(prefix="/v2/points", tags=["v2", "points"])


@router.get("/departures", response_model=PointsDataResponse)
async def all_departure_by_date(date: datetime.date, auth: Annotated[AuthContext, Depends(get_auth_context)]):
    data, errors = await fetch_departure_points(date, is_demo=auth.is_demo)
    return {
        "errors": errors,
        "data": data,
    }


@router.get("/destinations", response_model=PointsDataResponse)
async def all_destination_by_date(
    date: datetime.date,
    departure_point_ids: Annotated[tuple[list[int], list[str]], Depends(parse_point_ids)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
):
    data, errors = await fetch_destination_points(date, departure_point_ids, is_demo=auth.is_demo)
    return {
        "errors": errors,
        "data": data,
    }


@router.get("/truck-departures", response_model=PointsDataResponse)
async def truck_departure_points(date: datetime.date, auth: Annotated[AuthContext, Depends(get_auth_context)]):
    data, errors = await fetch_truck_departure_points(date, is_demo=auth.is_demo)
    return {
        "errors": errors,
        "data": data,
    }


@router.get("/truck-destinations", response_model=PointsDataResponse)
async def truck_destination_points(date: datetime.date, auth: Annotated[AuthContext, Depends(get_auth_context)]):
    data, errors = await fetch_truck_destination_points(date, is_demo=auth.is_demo)
    return {
        "errors": errors,
        "data": data,
    }
