from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends

from entrypoints.admin.api.crud_factory import register_crud_routes
from entrypoints.admin.dependencies.auth import request_auth
from entrypoints.admin.schemas.data_browser import (
    CompanyResponse,
    ContainerResponse,
    DropOffResponse,
    PointResponse,
    PointSynonymResponse,
    RouteSegmentListResponse,
    RouteSegmentResponse,
    RouteSegmentStatsResponse,
    ServiceResponse,
    SettingResponse,
)
from services.crud.base import WriteEvent
from services.crud.companies import crud_companies
from services.crud.containers import crud_containers
from services.crud.drop_off import crud_drop_off
from services.crud.point_synonyms import crud_point_synonyms
from services.crud.points import crud_points
from services.crud.route_segments import crud_route_segments
from services.crud.services import crud_services
from services.crud.settings import crud_settings
from shared.database import Database, get_database
from shared.orm.setting import SettingModel

router = APIRouter(prefix="/db", tags=["data-browser"])


async def _sync_settings_cache(
    event: WriteEvent[SettingModel], background_tasks: BackgroundTasks
) -> None:
    # The service owns keys/serialization/backend; scheduling stays here so
    # the write happens after the session commits.
    background_tasks.add_task(crud_settings.sync_cache, event)


# Route segments stats must be registered before the factory's
# /route-segments/{entity_id} routes, otherwise "stats" is parsed as an id.
@router.get("/route-segments/stats", response_model=RouteSegmentStatsResponse)
async def route_segments_stats(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        stats = await crud_route_segments.stats(session)
        return RouteSegmentStatsResponse.model_validate(stats, from_attributes=True)


register_crud_routes(
    router,
    name="companies",
    path="/companies",
    service=crud_companies,
    response_schema=CompanyResponse,
)
register_crud_routes(
    router,
    name="points",
    path="/points",
    service=crud_points,
    response_schema=PointResponse,
)
register_crud_routes(
    router,
    name="point_synonyms",
    path="/point-synonyms",
    service=crud_point_synonyms,
    response_schema=PointSynonymResponse,
)
register_crud_routes(
    router,
    name="containers",
    path="/containers",
    service=crud_containers,
    response_schema=ContainerResponse,
)
register_crud_routes(
    router,
    name="route_segments",
    path="/route-segments",
    service=crud_route_segments,
    response_schema=RouteSegmentResponse,
    list_response_schema=RouteSegmentListResponse,
)
register_crud_routes(
    router,
    name="services",
    path="/services",
    service=crud_services,
    response_schema=ServiceResponse,
)
register_crud_routes(
    router,
    name="drop_off",
    path="/drop-off",
    service=crud_drop_off,
    response_schema=DropOffResponse,
)
register_crud_routes(
    router,
    name="settings",
    path="/settings",
    service=crud_settings,
    response_schema=SettingResponse,
    on_write=_sync_settings_cache,
)
