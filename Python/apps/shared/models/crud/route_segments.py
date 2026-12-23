import datetime

from pydantic import BaseModel, field_validator
from shared.models.crud.base import strip_upper
from shared.orm.route import (
    ContainerOwner,
    ContainerShipmentTerms,
    ContainerTransferTerms,
    RouteType,
)


class PricePayload(BaseModel):
    container_id: int
    value: float | None = None
    currency: str
    conversation_percents: float = 0

    @field_validator("currency", mode="before")
    @classmethod
    def _normalize_currency(cls, value: object) -> object:
        return strip_upper(value)


class ServicePricePayload(BaseModel):
    service_id: int
    container_id: int | None = None
    currency: str
    price: float

    @field_validator("currency", mode="before")
    @classmethod
    def _normalize_currency(cls, value: object) -> object:
        return strip_upper(value)


class RouteSegmentCreate(BaseModel):
    company_id: int
    start_point_id: int
    end_point_id: int
    dropp_off_point_id: int | None = None
    effective_from: datetime.date
    effective_to: datetime.date
    comment: str | None = None
    timetable: str | None = None
    is_through: bool = True
    type: RouteType  # noqa: A003
    container_transfer_terms: ContainerTransferTerms
    container_shipment_terms: ContainerShipmentTerms
    container_owner: ContainerOwner
    prices: list[PricePayload] = []
    services: list[ServicePricePayload] = []

    @field_validator(
        "type",
        "container_transfer_terms",
        "container_shipment_terms",
        "container_owner",
        mode="before",
    )
    @classmethod
    def _normalize_enums(cls, value: object) -> object:
        return strip_upper(value)


# PATCH touches route-level fields only; nested prices/services are replaced
# wholesale by PUT, so this Patch is explicit rather than generated.
class RouteSegmentPatch(BaseModel):
    company_id: int | None = None
    start_point_id: int | None = None
    end_point_id: int | None = None
    dropp_off_point_id: int | None = None
    effective_from: datetime.date | None = None
    effective_to: datetime.date | None = None
    comment: str | None = None
    timetable: str | None = None
    is_through: bool | None = None
    type: RouteType | None = None  # noqa: A003
    container_transfer_terms: ContainerTransferTerms | None = None
    container_shipment_terms: ContainerShipmentTerms | None = None
    container_owner: ContainerOwner | None = None

    @field_validator(
        "type",
        "container_transfer_terms",
        "container_shipment_terms",
        "container_owner",
        mode="before",
    )
    @classmethod
    def _normalize_enums(cls, value: object) -> object:
        return strip_upper(value)
