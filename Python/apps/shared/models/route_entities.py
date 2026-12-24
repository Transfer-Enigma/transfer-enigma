from datetime import datetime

from pydantic import BaseModel, Field


class ContainerItem(BaseModel):
    id: int | str  # noqa: A003
    type: str  # noqa: A003
    size: int
    weight_from: float | int | None = None
    weight_to: float | int | None = None
    name: str = ""


class PriceItem(BaseModel):
    container: ContainerItem | None = None
    value: float
    currency: str
    conversation_percents: float = 0.0


class ServiceItem(BaseModel):
    segment_id: int | str
    service_id: int | None = None
    container_id: int | None = None
    vat_included: bool | None = None
    name: str
    description: str
    hint: str | None = None
    currency: str | None = None
    price: float | None = None
    checked: bool = False
    mandatory: bool = False
    included: bool = False
    conversation_percents: float = 0.0
    container: ContainerItem | None = Field(default=None, exclude=True)
    estimated: bool = False
    estimate_source_segment_id: int | None = None
    estimate_source_label: str | None = None
    is_rental: bool = False
    deposit_value: float | None = None
    deposit_currency: str | None = None
    rental_default_conversion: bool = False
    rental_pickup_mismatch: bool = False
    rental_pickup_name: str | None = None


class DropItem(BaseModel):
    price: float
    conversation_percents: float
    currency: str
    container: ContainerItem | None = Field(default=None, exclude=True)


class RouteSegment(BaseModel):
    id: int | str  # noqa: A003
    company: str | None
    type: str | None  # noqa: A003
    effectiveFrom: datetime | str
    effectiveTo: datetime | str
    startPointCountry: str
    startPointName: str
    endPointCountry: str
    endPointName: str
    comment: str | None = None
    timetable: str | None = None
    container_transfer_terms: str | None = None
    container_shipment_terms: str | None = None
    container_owner: str | None = None
    container_substituted: bool = False
    arrived_via_alternative_port: bool = False
    prices: list[PriceItem] = []


class RouteResult(BaseModel):
    segments: list[RouteSegment]
    drop: DropItem | None = None
    may_be_invalid: bool = False
    services: list[ServiceItem] = []
    drop_off_required: bool = Field(default=False, exclude=True)
    drop_options: list[DropItem] = Field(default_factory=list, exclude=True)
