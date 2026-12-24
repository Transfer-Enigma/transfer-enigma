from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query
from fastapi.params import Depends

from data.settings.cached import delete_settings_cache, set_settings_cache
from entrypoints.admin.dependencies.auth import request_auth
from entrypoints.admin.schemas.data_browser import (
    AlternativePortCreate,
    AlternativePortPatch,
    AlternativePortResponse,
    AlternativePortUpdate,
    CargoCodeMappingCreate,
    CargoCodeMappingPatch,
    CargoCodeMappingResponse,
    CargoCodeMappingUpdate,
    CargoGuardCreate,
    CargoGuardPatch,
    CargoGuardResponse,
    CargoGuardUpdate,
    CargoSanctionCreate,
    CargoSanctionPatch,
    CargoSanctionResponse,
    CargoSanctionUpdate,
    CompanyCreate,
    CompanyPatch,
    CompanyResponse,
    ContainerCreate,
    ContainerPatch,
    ContainerResponse,
    DropOffCreate,
    DropOffPatch,
    DropOffResponse,
    PointCreate,
    PointPatch,
    PointResponse,
    PointSynonymCreate,
    PointSynonymPatch,
    PointSynonymResponse,
    PointSynonymUpdate,
    RentalRateCreate,
    RentalRatePatch,
    RentalRateResponse,
    RentalRateUpdate,
    RouteSegmentCreate,
    RouteSegmentListResponse,
    RouteSegmentPatch,
    RouteSegmentResponse,
    RouteSegmentStatsResponse,
    ServiceCreate,
    ServicePatch,
    ServiceResponse,
    SettingCreate,
    SettingPatch,
    SettingResponse,
)
from services.crud.alternative_ports import crud_alternative_ports
from services.crud.cargo import crud_cargo_code_mappings, crud_cargo_guards, crud_cargo_sanctions
from services.crud.companies import crud_companies
from services.crud.containers import crud_containers
from services.crud.drop_off import crud_drop_off
from services.crud.point_synonyms import crud_point_synonyms
from services.crud.points import crud_points
from services.crud.rental_rates import crud_rental_rates
from services.crud.route_segments import crud_route_segments
from services.crud.services import crud_services
from services.crud.settings import crud_settings
from shared.database import Database, get_database
from shared.models.setting import SettingItem

router = APIRouter(prefix="/db", tags=["data-browser"])


# ─── Companies ────────────────────────────────────────────────────────────────


@router.get("/companies", response_model=list[CompanyResponse])
async def list_companies(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    q: str = Query("", description="Search by name"),
):
    async with db.session_context() as session:
        return await crud_companies.list(session, q=q)


@router.get("/companies/{company_id}", response_model=CompanyResponse)
async def get_company(
    company_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_companies.get(session, company_id)


@router.post("/companies", response_model=CompanyResponse, status_code=201)
async def create_company(
    payload: CompanyCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_companies.create(session, payload)


@router.put("/companies/{company_id}", response_model=CompanyResponse)
async def update_company(
    company_id: int,
    payload: CompanyCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_companies.update(session, company_id, payload)


@router.patch("/companies/{company_id}", response_model=CompanyResponse)
async def patch_company(
    company_id: int,
    payload: CompanyPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_companies.patch(session, company_id, payload)


@router.delete("/companies/{company_id}", status_code=204)
async def delete_company(
    company_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_companies.delete(session, company_id)


# ─── Points ────────────────────────────────────────────────────────────────────


@router.get("/points", response_model=list[PointResponse])
async def list_points(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    city: str = Query("", description="Filter by city"),
    country: str = Query("", description="Filter by country"),
):
    async with db.session_context() as session:
        return await crud_points.list(session, city=city, country=country)


@router.get("/points/{point_id}", response_model=PointResponse)
async def get_point(
    point_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_points.get(session, point_id)


@router.post("/points", response_model=PointResponse, status_code=201)
async def create_point(
    payload: PointCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_points.create(session, payload)


@router.put("/points/{point_id}", response_model=PointResponse)
async def update_point(
    point_id: int,
    payload: PointCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_points.update(session, point_id, payload)


@router.patch("/points/{point_id}", response_model=PointResponse)
async def patch_point(
    point_id: int,
    payload: PointPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_points.patch(session, point_id, payload)


@router.delete("/points/{point_id}", status_code=204)
async def delete_point(
    point_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_points.delete(session, point_id)


@router.get("/point-synonyms", response_model=list[PointSynonymResponse])
async def list_point_synonyms(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_point_synonyms.list(session)


@router.get("/point-synonyms/{synonym_id}", response_model=PointSynonymResponse)
async def get_point_synonym(
    synonym_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_point_synonyms.get(session, synonym_id)


@router.post("/point-synonyms", response_model=PointSynonymResponse, status_code=201)
async def create_point_synonym(
    payload: PointSynonymCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_point_synonyms.ensure_unique(session, payload.lang, payload.origin, payload.apply_mode)
        return await crud_point_synonyms.create(session, payload)


@router.put("/point-synonyms/{synonym_id}", response_model=PointSynonymResponse)
async def update_point_synonym(
    synonym_id: int,
    payload: PointSynonymUpdate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_point_synonyms.ensure_unique(
            session, payload.lang, payload.origin, payload.apply_mode, exclude_id=synonym_id
        )
        return await crud_point_synonyms.update(session, synonym_id, payload)


@router.patch("/point-synonyms/{synonym_id}", response_model=PointSynonymResponse)
async def patch_point_synonym(
    synonym_id: int,
    payload: PointSynonymPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_point_synonyms.ensure_patch_unique(session, synonym_id, payload)
        return await crud_point_synonyms.patch(session, synonym_id, payload)


@router.delete("/point-synonyms/{synonym_id}", status_code=204)
async def delete_point_synonym(
    synonym_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_point_synonyms.delete(session, synonym_id)


# ─── Alternative ports ──────────────────────────────────────────────────────────


@router.get("/alternative-ports", response_model=list[AlternativePortResponse])
async def list_alternative_ports(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_alternative_ports.list(session)


@router.get("/alternative-ports/{alternative_port_id}", response_model=AlternativePortResponse)
async def get_alternative_port(
    alternative_port_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_alternative_ports.get(session, alternative_port_id)


@router.post("/alternative-ports", response_model=AlternativePortResponse, status_code=201)
async def create_alternative_port(
    payload: AlternativePortCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_alternative_ports.create(session, payload)


@router.put("/alternative-ports/{alternative_port_id}", response_model=AlternativePortResponse)
async def update_alternative_port(
    alternative_port_id: int,
    payload: AlternativePortUpdate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_alternative_ports.update(session, alternative_port_id, payload)


@router.patch("/alternative-ports/{alternative_port_id}", response_model=AlternativePortResponse)
async def patch_alternative_port(
    alternative_port_id: int,
    payload: AlternativePortPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_alternative_ports.patch(session, alternative_port_id, payload)


@router.delete("/alternative-ports/{alternative_port_id}", status_code=204)
async def delete_alternative_port(
    alternative_port_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_alternative_ports.delete(session, alternative_port_id)


# ─── CargoSanction ──────────────────────────────────────────────────────────


@router.get("/cargo-sanctions", response_model=list[CargoSanctionResponse])
async def list_cargo_sanctions(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_sanctions.list(session)


@router.get("/cargo-sanctions/{cargo_sanction_id}", response_model=CargoSanctionResponse)
async def get_cargo_sanction(
    cargo_sanction_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_sanctions.get(session, cargo_sanction_id)


@router.post("/cargo-sanctions", response_model=CargoSanctionResponse, status_code=201)
async def create_cargo_sanction(
    payload: CargoSanctionCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_sanctions.create(session, payload)


@router.put("/cargo-sanctions/{cargo_sanction_id}", response_model=CargoSanctionResponse)
async def update_cargo_sanction(
    cargo_sanction_id: int,
    payload: CargoSanctionUpdate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_sanctions.update(session, cargo_sanction_id, payload)


@router.patch("/cargo-sanctions/{cargo_sanction_id}", response_model=CargoSanctionResponse)
async def patch_cargo_sanction(
    cargo_sanction_id: int,
    payload: CargoSanctionPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_sanctions.patch(session, cargo_sanction_id, payload)


@router.delete("/cargo-sanctions/{cargo_sanction_id}", status_code=204)
async def delete_cargo_sanction(
    cargo_sanction_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_cargo_sanctions.delete(session, cargo_sanction_id)


# ─── CargoGuard ──────────────────────────────────────────────────────────


@router.get("/cargo-guards", response_model=list[CargoGuardResponse])
async def list_cargo_guards(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_guards.list(session)


@router.get("/cargo-guards/{cargo_guard_id}", response_model=CargoGuardResponse)
async def get_cargo_guard(
    cargo_guard_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_guards.get(session, cargo_guard_id)


@router.post("/cargo-guards", response_model=CargoGuardResponse, status_code=201)
async def create_cargo_guard(
    payload: CargoGuardCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_guards.create(session, payload)


@router.put("/cargo-guards/{cargo_guard_id}", response_model=CargoGuardResponse)
async def update_cargo_guard(
    cargo_guard_id: int,
    payload: CargoGuardUpdate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_guards.update(session, cargo_guard_id, payload)


@router.patch("/cargo-guards/{cargo_guard_id}", response_model=CargoGuardResponse)
async def patch_cargo_guard(
    cargo_guard_id: int,
    payload: CargoGuardPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_guards.patch(session, cargo_guard_id, payload)


@router.delete("/cargo-guards/{cargo_guard_id}", status_code=204)
async def delete_cargo_guard(
    cargo_guard_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_cargo_guards.delete(session, cargo_guard_id)


# ─── CargoCodeMapping ──────────────────────────────────────────────────────────


@router.get("/cargo-code-mappings", response_model=list[CargoCodeMappingResponse])
async def list_cargo_code_mappings(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_code_mappings.list(session)


@router.get("/cargo-code-mappings/{cargo_code_mapping_id}", response_model=CargoCodeMappingResponse)
async def get_cargo_code_mapping(
    cargo_code_mapping_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_code_mappings.get(session, cargo_code_mapping_id)


@router.post("/cargo-code-mappings", response_model=CargoCodeMappingResponse, status_code=201)
async def create_cargo_code_mapping(
    payload: CargoCodeMappingCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_code_mappings.create(session, payload)


@router.put("/cargo-code-mappings/{cargo_code_mapping_id}", response_model=CargoCodeMappingResponse)
async def update_cargo_code_mapping(
    cargo_code_mapping_id: int,
    payload: CargoCodeMappingUpdate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_code_mappings.update(session, cargo_code_mapping_id, payload)


@router.patch("/cargo-code-mappings/{cargo_code_mapping_id}", response_model=CargoCodeMappingResponse)
async def patch_cargo_code_mapping(
    cargo_code_mapping_id: int,
    payload: CargoCodeMappingPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_cargo_code_mappings.patch(session, cargo_code_mapping_id, payload)


@router.delete("/cargo-code-mappings/{cargo_code_mapping_id}", status_code=204)
async def delete_cargo_code_mapping(
    cargo_code_mapping_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_cargo_code_mappings.delete(session, cargo_code_mapping_id)


# ─── Rental rates ─────────────────────────────────────────────────────────────


@router.get("/rental-rates", response_model=list[RentalRateResponse])
async def list_rental_rates(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_rental_rates.list(session)


@router.get("/rental-rates/{rental_rate_id}", response_model=RentalRateResponse)
async def get_rental_rate(
    rental_rate_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_rental_rates.get(session, rental_rate_id)


@router.post("/rental-rates", response_model=RentalRateResponse, status_code=201)
async def create_rental_rate(
    payload: RentalRateCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_rental_rates.create(session, payload)


@router.put("/rental-rates/{rental_rate_id}", response_model=RentalRateResponse)
async def update_rental_rate(
    rental_rate_id: int,
    payload: RentalRateUpdate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_rental_rates.update(session, rental_rate_id, payload)


@router.patch("/rental-rates/{rental_rate_id}", response_model=RentalRateResponse)
async def patch_rental_rate(
    rental_rate_id: int,
    payload: RentalRatePatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_rental_rates.patch(session, rental_rate_id, payload)


@router.delete("/rental-rates/{rental_rate_id}", status_code=204)
async def delete_rental_rate(
    rental_rate_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_rental_rates.delete(session, rental_rate_id)


# ─── Containers ────────────────────────────────────────────────────────────────


@router.get("/containers", response_model=list[ContainerResponse])
async def list_containers(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    size: int | None = Query(None, description="Filter by size"),
    type: str | None = Query(  # noqa: A002
        None, description="Filter by container type suffix (e.g. DC, HC or RF)", pattern=r"^[A-Za-z0-9]{1,6}$"
    ),
    weight_from: float | None = Query(None, description="Min weight"),
    weight_to: float | None = Query(None, description="Max weight"),
):
    async with db.session_context() as session:
        return await crud_containers.list(session, size=size, type=type, weight_from=weight_from, weight_to=weight_to)


@router.get("/containers/{container_id}", response_model=ContainerResponse)
async def get_container(
    container_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_containers.get(session, container_id)


@router.post("/containers", response_model=ContainerResponse, status_code=201)
async def create_container(
    payload: ContainerCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_containers.create(session, payload)


@router.put("/containers/{container_id}", response_model=ContainerResponse)
async def update_container(
    container_id: int,
    payload: ContainerCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_containers.update(session, container_id, payload)


@router.patch("/containers/{container_id}", response_model=ContainerResponse)
async def patch_container(
    container_id: int,
    payload: ContainerPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_containers.patch(session, container_id, payload)


@router.delete("/containers/{container_id}", status_code=204)
async def delete_container(
    container_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_containers.delete(session, container_id)


# ─── Route Segments ─────────────────────────────────────────────────────────────


@router.get("/route-segments", response_model=list[RouteSegmentListResponse])
async def list_route_segments(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    company_id: int | None = Query(None),
    start_point_id: int | None = Query(None),
    end_point_id: int | None = Query(None),
    type: str | None = Query(None),  # noqa: A002
):
    async with db.session_context() as session:
        return await crud_route_segments.list(
            session, company_id=company_id, start_point_id=start_point_id, end_point_id=end_point_id, type=type
        )


@router.get("/route-segments/stats", response_model=RouteSegmentStatsResponse)
async def route_segments_stats(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_route_segments.stats(session)


@router.get("/route-segments/{segment_id}", response_model=RouteSegmentResponse)
async def get_route_segment(
    segment_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_route_segments.get(session, segment_id)


@router.post("/route-segments", response_model=RouteSegmentResponse, status_code=201)
async def create_route_segment(
    payload: RouteSegmentCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_route_segments.create(session, payload)


@router.put("/route-segments/{segment_id}", response_model=RouteSegmentResponse)
async def update_route_segment(
    segment_id: int,
    payload: RouteSegmentCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_route_segments.update(session, segment_id, payload)


@router.patch("/route-segments/{segment_id}", response_model=RouteSegmentResponse)
async def patch_route_segment(
    segment_id: int,
    payload: RouteSegmentPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_route_segments.patch(session, segment_id, payload)


@router.delete("/route-segments/{segment_id}", status_code=204)
async def delete_route_segment(
    segment_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_route_segments.delete(session, segment_id)


# ─── Services ──────────────────────────────────────────────────────────────────


@router.get("/services", response_model=list[ServiceResponse])
async def list_services(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    q: str = Query("", description="Search by name or internal_name"),
):
    async with db.session_context() as session:
        return await crud_services.list(session, q=q)


@router.get("/services/{service_id}", response_model=ServiceResponse)
async def get_service(
    service_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_services.get(session, service_id)


@router.post("/services", response_model=ServiceResponse, status_code=201)
async def create_service(
    payload: ServiceCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_services.create(session, payload)


@router.put("/services/{service_id}", response_model=ServiceResponse)
async def update_service(
    service_id: int,
    payload: ServiceCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_services.update(session, service_id, payload)


@router.patch("/services/{service_id}", response_model=ServiceResponse)
async def patch_service(
    service_id: int,
    payload: ServicePatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_services.patch(session, service_id, payload)


@router.delete("/services/{service_id}", status_code=204)
async def delete_service(
    service_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_services.delete(session, service_id)


# ─── Drop-off ──────────────────────────────────────────────────────────────────


@router.get("/drop-off", response_model=list[DropOffResponse])
async def list_drop_off(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    company_id: int | None = Query(None),
    container_id: int | None = Query(None),
):
    async with db.session_context() as session:
        return await crud_drop_off.list(session, company_id=company_id, container_id=container_id)


@router.get("/drop-off/{drop_id}", response_model=DropOffResponse)
async def get_drop_off(
    drop_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_drop_off.get(session, drop_id)


@router.post("/drop-off", response_model=DropOffResponse, status_code=201)
async def create_drop_off(
    payload: DropOffCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_drop_off.create(session, payload)


@router.put("/drop-off/{drop_id}", response_model=DropOffResponse)
async def update_drop_off(
    drop_id: int,
    payload: DropOffCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_drop_off.update(session, drop_id, payload)


@router.patch("/drop-off/{drop_id}", response_model=DropOffResponse)
async def patch_drop_off(
    drop_id: int,
    payload: DropOffPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_drop_off.patch(session, drop_id, payload)


@router.delete("/drop-off/{drop_id}", status_code=204)
async def delete_drop_off(
    drop_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        await crud_drop_off.delete(session, drop_id)


# ─── Settings ──────────────────────────────────────────────────────────────────


@router.get("/settings", response_model=list[SettingResponse])
async def list_settings(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    group: str = Query("", description="Filter by group"),
    q: str = Query("", description="Search by name"),
):
    async with db.session_context() as session:
        return await crud_settings.list(session, group=group, q=q)


@router.get("/settings/{setting_id}", response_model=SettingResponse)
async def get_setting(
    setting_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        return await crud_settings.get(session, setting_id)


@router.post("/settings", response_model=SettingResponse, status_code=201)
async def create_setting(
    payload: SettingCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    background_tasks: BackgroundTasks,
):
    async with db.session_context() as session:
        result = await crud_settings.create(session, payload)
    background_tasks.add_task(set_settings_cache, SettingItem(**result.model_dump()))
    return result


@router.put("/settings/{setting_id}", response_model=SettingResponse)
async def update_setting(
    setting_id: int,
    payload: SettingCreate,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    background_tasks: BackgroundTasks,
):
    async with db.session_context() as session:
        old = await crud_settings.get(session, setting_id)
        result = await crud_settings.update(session, setting_id, payload)
    background_tasks.add_task(set_settings_cache, SettingItem(**result.model_dump()))
    if old.group != result.group or old.name != result.name:
        background_tasks.add_task(delete_settings_cache, old.group, old.name)
    return result


@router.patch("/settings/{setting_id}", response_model=SettingResponse)
async def patch_setting(
    setting_id: int,
    payload: SettingPatch,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    background_tasks: BackgroundTasks,
):
    async with db.session_context() as session:
        old = await crud_settings.get(session, setting_id)
        result = await crud_settings.patch(session, setting_id, payload)
    background_tasks.add_task(set_settings_cache, SettingItem(**result.model_dump()))
    if old.group != result.group or old.name != result.name:
        background_tasks.add_task(delete_settings_cache, old.group, old.name)
    return result


@router.delete("/settings/{setting_id}", status_code=204)
async def delete_setting(
    setting_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    background_tasks: BackgroundTasks,
):
    async with db.session_context() as session:
        setting = await crud_settings.get(session, setting_id)
        await crud_settings.delete(session, setting_id)
    background_tasks.add_task(delete_settings_cache, setting.group, setting.name)
