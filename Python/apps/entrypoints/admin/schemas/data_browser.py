import datetime
import json

from pydantic import BaseModel, ConfigDict, field_validator
from shared.models.lang import Lang
from shared.models.settings import SettingType
from shared.orm.container import ContainerType
from shared.orm.point_synonym import PointSynonymApplyMode
from shared.orm.route import (
    ContainerOwner,
    ContainerShipmentTerms,
    ContainerTransferTerms,
    RouteType,
)


class _OrmResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ─── Companies ────────────────────────────────────────────────────────────────


class CompanyResponse(_OrmResponse):
    id: int  # noqa: A003
    name: str


# ─── Points ───────────────────────────────────────────────────────────────────


class PointResponse(_OrmResponse):
    id: int  # noqa: A003
    city: str
    country: str
    RU_city: str | None
    RU_country: str | None


# ─── Point Synonyms ──────────────────────────────────────────────────────────


class PointSynonymResponse(_OrmResponse):
    id: int  # noqa: A003
    lang: Lang
    origin: str
    synonyms: list[str]
    apply_mode: PointSynonymApplyMode

    @field_validator("synonyms", mode="before")
    @classmethod
    def _parse_synonyms(cls, value: str | list[str]) -> list[str]:
        # The ORM column stores the list as JSON text.
        return json.loads(value) if isinstance(value, str) else value


# ─── Containers ───────────────────────────────────────────────────────────────


class ContainerResponse(_OrmResponse):
    id: int  # noqa: A003
    size: int
    weight_from: float
    weight_to: float
    name: str
    type: ContainerType  # noqa: A003


# ─── Route Segments (composite) ───────────────────────────────────────────────


class PriceResponse(_OrmResponse):
    id: int  # noqa: A003
    container_id: int
    value: float | None
    currency: str
    conversation_percents: float


class ServicePriceResponse(_OrmResponse):
    id: int  # noqa: A003
    service_id: int
    container_id: int | None
    currency: str
    price: float


class RouteSegmentTopCompanyResponse(_OrmResponse):
    company_id: int
    name: str
    count: int


class RouteSegmentStatsResponse(BaseModel):
    total_segments: int
    by_type: dict[str, int]
    by_is_through: dict[str, int]
    by_container_owner: dict[str, int]
    top_companies: list[RouteSegmentTopCompanyResponse]


class RouteSegmentListResponse(_OrmResponse):
    id: int  # noqa: A003
    company_id: int
    start_point_id: int
    end_point_id: int
    type: RouteType  # noqa: A003
    effective_from: datetime.date
    effective_to: datetime.date
    is_through: bool
    container_transfer_terms: ContainerTransferTerms | None = None
    container_shipment_terms: ContainerShipmentTerms | None = None
    container_owner: ContainerOwner


class RouteSegmentResponse(_OrmResponse):
    id: int  # noqa: A003
    company_id: int
    start_point_id: int
    end_point_id: int
    dropp_off_point_id: int | None
    effective_from: datetime.date
    effective_to: datetime.date
    comment: str | None
    timetable: str | None
    is_through: bool
    type: RouteType  # noqa: A003
    container_transfer_terms: ContainerTransferTerms
    container_shipment_terms: ContainerShipmentTerms
    container_owner: ContainerOwner
    prices: list[PriceResponse]
    services: list[ServicePriceResponse]


# ─── Services ──────────────────────────────────────────────────────────────────


class ServiceResponse(_OrmResponse):
    id: int  # noqa: A003
    name: str
    internal_name: str
    description: str
    hint: str | None
    mandatory: bool
    default: bool


# ─── Drop-off ─────────────────────────────────────────────────────────────────


class DropOffResponse(_OrmResponse):
    id: int  # noqa: A003
    container_id: int
    company_id: int
    start_point_id: int | None
    end_point_id: int | None
    effective_from: datetime.date
    effective_to: datetime.date
    price: float
    conversation_percents: float
    currency: str


# ─── Settings ──────────────────────────────────────────────────────────────────


class SettingResponse(_OrmResponse):
    id: int  # noqa: A003
    group: str
    name: str
    description: str | None
    value_type: SettingType
    value: str | None
    locked: bool = False


# ─── Cache Policies ────────────────────────────────────────────────────────────


class CacheInvalidateResponse(BaseModel):
    deleted: int


class CacheEntryItem(BaseModel):
    key: str
    value: str


class CacheEntriesResponse(BaseModel):
    policy_id: int
    prefix: str
    count: int
    entries: list[CacheEntryItem]


class CachePolicyResponse(_OrmResponse):
    id: int  # noqa: A003
    source: str | None
    entity: str
    enabled: bool
    ttl: int


__all__ = [
    "CacheEntriesResponse",
    "CacheEntryItem",
    "CacheInvalidateResponse",
    "CachePolicyResponse",
    "CompanyResponse",
    "ContainerResponse",
    "DropOffResponse",
    "PointResponse",
    "PointSynonymResponse",
    "PriceResponse",
    "RouteSegmentListResponse",
    "RouteSegmentResponse",
    "RouteSegmentStatsResponse",
    "ServicePriceResponse",
    "ServiceResponse",
    "SettingResponse",
]
