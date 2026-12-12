import asyncio
import datetime
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from fastapi import HTTPException
from starlette.status import HTTP_500_INTERNAL_SERVER_ERROR

from data.fesco import api_client
from data.fesco.api_client.transformers.points import transform_points as map_fesco
from data.internal import aggregators
from data.internal.aggregators.transformers.points import transform_points as map_custom
from data.settings.cached import get_setting_cached
from entrypoints.user.schemas.errors import RouteError
from services.points.group import group_companies, group_transfers, raw_point_from_dict
from shared.models.group_points import GroupedPointWithPort
from shared.orm.company import CompanyModel
from shared.orm.point import PointModel


async def _strip_demo_fields_from_points(data: list[GroupedPointWithPort], is_demo: bool) -> None:
    if not is_demo:
        return

    setting = await get_setting_cached("feature-flag", "demo-excluded-fields")
    excluded_fields = setting.value if setting and isinstance(setting.value, list) else []
    if "company" not in excluded_fields:
        return

    for point in data:
        point.companies = set()
        for port in point.ports:
            port.companies = set()


async def _group_points(data: Sequence[Mapping[str, Any]], is_demo: bool) -> list[GroupedPointWithPort]:
    result = group_transfers(group_companies([raw_point_from_dict(point) for point in data], {"FESCO"}), {"FESCO"})
    await _strip_demo_fields_from_points(result, is_demo)
    return result


async def fetch_departure_points(
    date: datetime.date, *, is_demo: bool
) -> tuple[list[GroupedPointWithPort], list[RouteError]]:
    fesco_points: Iterator[dict[str, Any]]
    custom_points: list[tuple[PointModel, CompanyModel]]

    fesco_points, custom_points = await asyncio.gather(
        api_client.get_departure_points_by_date(date),
        aggregators.get_departure_points(date=date),
        return_exceptions=True,
    )

    errors: list[RouteError] = []
    data: list[Mapping[str, Any]] = []

    if isinstance(fesco_points, BaseException):
        errors.append(RouteError(error_type=str(type(fesco_points)), error_text=str(fesco_points), source="external"))
    else:
        data.extend(map_fesco(fesco_points))

    if isinstance(custom_points, BaseException):
        errors.append(RouteError(error_type=str(type(custom_points)), error_text=str(custom_points), source="internal"))
    else:
        data.extend(map_custom(custom_points))

    return await _group_points(data, is_demo), errors


async def fetch_destination_points(
    date: datetime.date,
    departure_point_ids: tuple[list[int], list[str]],
    *,
    is_demo: bool,
) -> tuple[list[GroupedPointWithPort], list[RouteError]]:
    coros = [aggregators.get_destination_points(date=date)]

    _, external_point_ids = departure_point_ids

    for point_id in external_point_ids:
        coros.append(api_client.get_destination_points_by_date(date, point_id))

    results = await asyncio.gather(
        *coros,
        return_exceptions=True,
    )

    errors: list[RouteError] = []
    data: list[Mapping[str, Any]] = []

    if not results:
        raise HTTPException(HTTP_500_INTERNAL_SERVER_ERROR, detail="Unknown error: no results")

    fesco_points_array: list[Iterator[dict[str, Any]] | BaseException]
    custom_points, *fesco_points_array = results
    if isinstance(custom_points, BaseException):
        errors.append(RouteError(error_type=str(type(custom_points)), error_text=str(custom_points), source="internal"))
    else:
        data.extend(map_custom(custom_points))

    for fesco_points in fesco_points_array:
        if isinstance(fesco_points, BaseException):
            errors.append(
                RouteError(error_type=str(type(fesco_points)), error_text=str(fesco_points), source="external")
            )
        else:
            data.extend(map_fesco(fesco_points))

    return await _group_points(data, is_demo), errors


async def fetch_truck_departure_points(
    date: datetime.date, *, is_demo: bool
) -> tuple[list[GroupedPointWithPort], list[RouteError]]:
    try:
        data: list[dict[str, Any]] = map_custom(await aggregators.get_truck_departure_points(date=date))
    except Exception as ex:
        return [], [RouteError(error_type=str(type(ex)), error_text=str(ex), source="internal")]

    return await _group_points(data, is_demo), []


async def fetch_truck_destination_points(
    date: datetime.date, *, is_demo: bool
) -> tuple[list[GroupedPointWithPort], list[RouteError]]:
    try:
        data: list[dict[str, Any]] = map_custom(await aggregators.get_truck_destination_points(date=date))
    except Exception as ex:
        return [], [RouteError(error_type=str(type(ex)), error_text=str(ex), source="internal")]

    return await _group_points(data, is_demo), []
