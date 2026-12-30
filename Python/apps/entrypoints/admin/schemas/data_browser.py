import datetime
import json

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from shared.models.container_designation import normalize_container_suffix
from shared.models.lang import Lang
from shared.orm import SettingType
from shared.orm.alternative_port import AlternativePortModel
from shared.orm.cache_policy import CachePolicyModel
from shared.orm.cargo import CargoCodeMappingModel, CargoGuardModel, CargoSanctionModel
from shared.orm.company import CompanyModel
from shared.orm.container import ContainerModel
from shared.orm.drop import DropModel
from shared.orm.point import PointModel
from shared.orm.point_synonym import PointSynonymApplyMode, PointSynonymModel
from shared.orm.rental import RentalRateModel
from shared.orm.route import PriceModel, RouteModel, ServicePriceModel
from shared.orm.service import ServiceModel
from shared.orm.setting import SettingModel

# ─── Companies ────────────────────────────────────────────────────────────────


class CompanyCreate(BaseModel):
    name: str


class CompanyPatch(BaseModel):
    name: str | None = None


class CompanyResponse(BaseModel):
    id: int  # noqa: A003
    name: str

    @classmethod
    def from_model(cls, model: CompanyModel) -> CompanyResponse:
        return cls(id=model.id, name=model.name)


# ─── Points ───────────────────────────────────────────────────────────────────


class PointCreate(BaseModel):
    city: str
    country: str
    RU_city: str | None = None
    RU_country: str | None = None


class PointPatch(BaseModel):
    city: str | None = None
    country: str | None = None
    RU_city: str | None = None
    RU_country: str | None = None


class PointResponse(BaseModel):
    id: int  # noqa: A003
    city: str
    country: str
    RU_city: str | None
    RU_country: str | None

    @classmethod
    def from_model(cls, model: PointModel) -> PointResponse:
        return cls(
            id=model.id,
            city=model.city,
            country=model.country,
            RU_city=model.RU_city,
            RU_country=model.RU_country,
        )


def _require_plain_name(name: str, field: str) -> None:
    if "(" in name or ")" in name:
        raise ValueError(f"{field} must not contain brackets: {name!r}")


class PointSynonymFields(BaseModel):
    lang: Lang
    origin: str = Field(min_length=1, max_length=100)
    synonyms: list[str]
    apply_mode: PointSynonymApplyMode

    @field_validator("lang", mode="before")
    @classmethod
    def normalize_lang(cls, value: str | Lang) -> str:
        return str(value).strip().upper()

    @field_validator("apply_mode", mode="before")
    @classmethod
    def normalize_apply_mode(cls, value: str | PointSynonymApplyMode) -> str:
        return str(value).strip().upper()

    @field_validator("origin", mode="before")
    @classmethod
    def normalize_origin(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("origin must be a string")
        normalized = value.strip()
        if not normalized:
            raise ValueError("origin must not be empty")
        _require_plain_name(normalized, "origin")
        return normalized

    @field_validator("synonyms", mode="before")
    @classmethod
    def parse_synonyms(cls, value: list[str]) -> list[str]:
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError("synonyms must be a JSON array of strings")
        result = list(dict.fromkeys(item.strip() for item in value if item.strip()))
        for synonym in result:
            _require_plain_name(synonym, "synonyms")
        return result

    @model_validator(mode="after")
    def drop_synonyms_equal_to_origin(self) -> PointSynonymFields:
        origin_key = self.origin.casefold()
        self.synonyms = [synonym for synonym in self.synonyms if synonym.casefold() != origin_key]
        return self


class PointSynonymCreate(PointSynonymFields):
    pass


class PointSynonymUpdate(PointSynonymFields):
    pass


class PointSynonymPatch(BaseModel):
    lang: Lang | None = None
    origin: str | None = Field(default=None, min_length=1, max_length=100)
    synonyms: list[str] | None = None
    apply_mode: PointSynonymApplyMode | None = None

    @field_validator("lang", mode="before")
    @classmethod
    def normalize_lang(cls, value: str | Lang | None) -> str | None:
        return str(value).strip().upper() if value is not None else None

    @field_validator("apply_mode", mode="before")
    @classmethod
    def normalize_apply_mode(cls, value: str | PointSynonymApplyMode | None) -> str | None:
        return str(value).strip().upper() if value is not None else None

    @field_validator("origin", mode="before")
    @classmethod
    def normalize_origin(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("origin must be a string")
        normalized = value.strip()
        if not normalized:
            raise ValueError("origin must not be empty")
        _require_plain_name(normalized, "origin")
        return normalized

    @field_validator("synonyms", mode="before")
    @classmethod
    def parse_synonyms(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return PointSynonymFields.parse_synonyms(value)

    @model_validator(mode="after")
    def reject_explicit_nulls(self) -> PointSynonymPatch:
        """A field sent as explicit null is a client bug: reject it instead of
        silently ignoring it. Omitting the field keeps its current value."""
        null_fields = [name for name in self.model_fields_set if getattr(self, name) is None]
        if null_fields:
            raise ValueError(f"fields {sorted(null_fields)} must not be null; omit them to keep their values")
        return self


class PointSynonymResponse(BaseModel):
    id: int  # noqa: A003
    lang: Lang
    origin: str
    synonyms: list[str]
    apply_mode: PointSynonymApplyMode

    @classmethod
    def from_model(cls, model: PointSynonymModel) -> PointSynonymResponse:
        return cls(
            id=model.id,
            lang=model.lang,
            origin=model.origin,
            synonyms=json.loads(model.synonyms),
            apply_mode=model.apply_mode,
        )


# ─── Alternative ports ────────────────────────────────────────────────────────


class AlternativePortCreate(BaseModel):
    point_id: int
    alternative_point_id: int


class AlternativePortUpdate(BaseModel):
    point_id: int
    alternative_point_id: int


class AlternativePortPatch(BaseModel):
    point_id: int | None = None
    alternative_point_id: int | None = None


class AlternativePortResponse(BaseModel):
    id: int  # noqa: A003
    point_id: int
    alternative_point_id: int

    @classmethod
    def from_model(cls, model: AlternativePortModel) -> AlternativePortResponse:
        return cls(
            id=model.id,
            point_id=model.point_id,
            alternative_point_id=model.alternative_point_id,
        )


# ─── Cargo reference codes ────────────────────────────────────────────────────


def _normalize_cargo_code(value: str) -> str:
    normalized = value.strip().replace(" ", "").replace(".", "")
    if not normalized or not normalized.isdigit():
        raise ValueError("code must contain only digits")
    return normalized


class CargoSanctionCreate(BaseModel):
    code: str
    sanctioned: bool
    price_threshold: float | None = None
    threshold_currency: str | None = None
    description: str | None = None

    @field_validator("code")
    @classmethod
    def _validate_code(cls, value: str) -> str:
        return _normalize_cargo_code(value)

    @field_validator("threshold_currency")
    @classmethod
    def _normalize_threshold_currency(cls, value: str | None) -> str | None:
        return value.strip().upper() if value and value.strip() else None


class CargoSanctionUpdate(CargoSanctionCreate):
    pass


class CargoSanctionPatch(BaseModel):
    code: str | None = None
    sanctioned: bool | None = None
    price_threshold: float | None = None
    threshold_currency: str | None = None
    description: str | None = None

    @field_validator("code")
    @classmethod
    def _validate_code(cls, value: str | None) -> str | None:
        return _normalize_cargo_code(value) if value is not None else None


class CargoSanctionResponse(BaseModel):
    id: int  # noqa: A003
    code: str
    sanctioned: bool
    price_threshold: float | None = None
    threshold_currency: str | None = None
    description: str | None = None

    @classmethod
    def from_model(cls, model: CargoSanctionModel) -> CargoSanctionResponse:
        return cls(
            id=model.id,
            code=model.code,
            sanctioned=model.sanctioned,
            price_threshold=model.price_threshold,
            threshold_currency=model.threshold_currency,
            description=model.description,
        )


class CargoGuardCreate(BaseModel):
    code: str
    guard_required: bool
    description: str | None = None

    @field_validator("code")
    @classmethod
    def _validate_code(cls, value: str) -> str:
        return _normalize_cargo_code(value)


class CargoGuardUpdate(CargoGuardCreate):
    pass


class CargoGuardPatch(BaseModel):
    code: str | None = None
    guard_required: bool | None = None
    description: str | None = None

    @field_validator("code")
    @classmethod
    def _validate_code(cls, value: str | None) -> str | None:
        return _normalize_cargo_code(value) if value is not None else None


class CargoGuardResponse(BaseModel):
    id: int  # noqa: A003
    code: str
    guard_required: bool
    description: str | None = None

    @classmethod
    def from_model(cls, model: CargoGuardModel) -> CargoGuardResponse:
        return cls(
            id=model.id,
            code=model.code,
            guard_required=model.guard_required,
            description=model.description,
        )


class CargoCodeMappingCreate(BaseModel):
    code: str
    name: str

    @field_validator("code")
    @classmethod
    def _validate_code(cls, value: str) -> str:
        return _normalize_cargo_code(value)


class CargoCodeMappingUpdate(CargoCodeMappingCreate):
    pass


class CargoCodeMappingPatch(BaseModel):
    code: str | None = None
    name: str | None = None

    @field_validator("code")
    @classmethod
    def _validate_code(cls, value: str | None) -> str | None:
        return _normalize_cargo_code(value) if value is not None else None


class CargoCodeMappingResponse(BaseModel):
    id: int  # noqa: A003
    code: str
    name: str

    @classmethod
    def from_model(cls, model: CargoCodeMappingModel) -> CargoCodeMappingResponse:
        return cls(id=model.id, code=model.code, name=model.name)


# ─── Rental rates ─────────────────────────────────────────────────────────────


def _normalize_optional_currency(value: str | None) -> str | None:
    return value.strip().upper() if value and value.strip() else None


def _to_date(value: datetime.date) -> datetime.date:
    return value.date() if isinstance(value, datetime.datetime) else value


class RentalRateCreate(BaseModel):
    pickup_point_id: int
    return_point_id: int
    container_id: int
    price: float | None = None
    currency: str | None = None
    conversation_percents: float | None = None
    deposit_value: float | None = None
    deposit_currency: str | None = None
    free_days: int | None = Field(default=None, ge=0)
    daily_rate: float | None = None
    daily_currency: str | None = None
    effective_from: datetime.date
    effective_to: datetime.date

    @field_validator("currency", "deposit_currency", "daily_currency")
    @classmethod
    def _normalize_currencies(cls, value: str | None) -> str | None:
        return _normalize_optional_currency(value)


class RentalRateUpdate(RentalRateCreate):
    pass


class RentalRatePatch(BaseModel):
    pickup_point_id: int | None = None
    return_point_id: int | None = None
    container_id: int | None = None
    price: float | None = None
    currency: str | None = None
    conversation_percents: float | None = None
    deposit_value: float | None = None
    deposit_currency: str | None = None
    free_days: int | None = Field(default=None, ge=0)
    daily_rate: float | None = None
    daily_currency: str | None = None
    effective_from: datetime.date | None = None
    effective_to: datetime.date | None = None

    @field_validator("currency", "deposit_currency", "daily_currency")
    @classmethod
    def _normalize_currencies(cls, value: str | None) -> str | None:
        return _normalize_optional_currency(value)


class RentalRateResponse(BaseModel):
    id: int  # noqa: A003
    pickup_point_id: int
    return_point_id: int
    container_id: int
    price: float | None = None
    currency: str | None = None
    conversation_percents: float | None = None
    deposit_value: float | None = None
    deposit_currency: str | None = None
    free_days: int | None = None
    daily_rate: float | None = None
    daily_currency: str | None = None
    effective_from: datetime.date
    effective_to: datetime.date

    @classmethod
    def from_model(cls, model: RentalRateModel) -> RentalRateResponse:
        return cls(
            id=model.id,
            pickup_point_id=model.pickup_point_id,
            return_point_id=model.return_point_id,
            container_id=model.container_id,
            price=model.price,
            currency=model.currency,
            conversation_percents=model.conversation_percents,
            deposit_value=model.deposit_value,
            deposit_currency=model.deposit_currency,
            free_days=model.free_days,
            daily_rate=model.daily_rate,
            daily_currency=model.daily_currency,
            effective_from=_to_date(model.effective_from),
            effective_to=_to_date(model.effective_to),
        )


# ─── Containers ───────────────────────────────────────────────────────────────


class ContainerCreate(BaseModel):
    size: int
    weight_from: float
    weight_to: float
    name: str
    type: str  # noqa: A003

    @field_validator("type", mode="before")
    @classmethod
    def _normalize_type(cls, value: object) -> object:
        return normalize_container_suffix(value) if isinstance(value, str) else value


class ContainerPatch(BaseModel):
    size: int | None = None
    weight_from: float | None = None
    weight_to: float | None = None
    name: str | None = None
    type: str | None = None  # noqa: A003

    @field_validator("type", mode="before")
    @classmethod
    def _normalize_type(cls, value: object) -> object:
        return normalize_container_suffix(value) if isinstance(value, str) else value


class ContainerResponse(BaseModel):
    id: int  # noqa: A003
    size: int
    weight_from: float
    weight_to: float
    name: str
    type: str  # noqa: A003

    @classmethod
    def from_model(cls, model: ContainerModel) -> ContainerResponse:
        return cls(
            id=model.id,
            size=model.size,
            weight_from=model.weight_from,
            weight_to=model.weight_to,
            name=model.name,
            type=str(model.type).strip().upper(),
        )


# ─── Route Segments (composite) ────────────────────────────────────────────────


class PricePayload(BaseModel):
    container_id: int
    value: float | None = None
    currency: str
    conversation_percents: float = 0


class ServicePricePayload(BaseModel):
    service_id: int
    container_id: int | None = None
    currency: str | None = None
    price: float | None = None


class PriceResponse(BaseModel):
    id: int  # noqa: A003
    container_id: int
    value: float | None
    currency: str
    conversation_percents: float

    @classmethod
    def from_model(cls, model: PriceModel) -> PriceResponse:
        return cls(
            id=model.id,
            container_id=model.container_id,
            value=model.value,
            currency=model.currency,
            conversation_percents=model.conversation_percents,
        )


class ServicePriceResponse(BaseModel):
    id: int  # noqa: A003
    service_id: int
    container_id: int | None
    currency: str | None
    price: float | None

    @classmethod
    def from_model(cls, model: ServicePriceModel) -> ServicePriceResponse:
        return cls(
            id=model.id,
            service_id=model.service_id,
            container_id=model.container_id,
            currency=model.currency,
            price=model.price,
        )


class RouteSegmentCreate(BaseModel):
    company_id: int
    start_point_id: int
    end_point_id: int
    dropp_off_point_id: int | None = None
    effective_from: str  # YYYY-MM-DD
    effective_to: str  # YYYY-MM-DD
    comment: str | None = None
    timetable: str | None = None
    is_through: bool = True
    type: str  # noqa: A003  # "SEA" or "RAIL"
    container_transfer_terms: str  # FIFO, FILO, LIFO, LILO
    container_shipment_terms: str  # FOR, FOB, FCA
    container_owner: str  # COC, SOC
    prices: list[PricePayload] = []
    services: list[ServicePricePayload] = []


class RouteSegmentPatch(BaseModel):
    company_id: int | None = None
    start_point_id: int | None = None
    end_point_id: int | None = None
    dropp_off_point_id: int | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    comment: str | None = None
    timetable: str | None = None
    is_through: bool | None = None
    type: str | None = None  # noqa: A003
    container_transfer_terms: str | None = None
    container_shipment_terms: str | None = None
    container_owner: str | None = None


class RouteSegmentStatsResponse(BaseModel):
    total_segments: int
    by_type: dict[str, int]
    by_is_through: dict[str, int]
    by_container_owner: dict[str, int]
    top_companies: list[dict]


class RouteSegmentListResponse(BaseModel):
    id: int  # noqa: A003
    company_id: int
    start_point_id: int
    end_point_id: int
    type: str  # noqa: A003
    effective_from: str
    effective_to: str
    is_through: bool
    container_transfer_terms: str | None = None
    container_shipment_terms: str | None = None
    container_owner: str

    @classmethod
    def from_model(cls, model: RouteModel) -> RouteSegmentListResponse:
        return cls(
            id=model.id,
            company_id=model.company_id,
            start_point_id=model.start_point_id,
            end_point_id=model.end_point_id,
            type=model.type.value,
            effective_from=model.effective_from.isoformat(),
            effective_to=model.effective_to.isoformat(),
            is_through=model.is_through,
            container_transfer_terms=model.container_transfer_terms.value,
            container_shipment_terms=model.container_shipment_terms.value,
            container_owner=model.container_owner.value,
        )


class RouteSegmentResponse(BaseModel):
    id: int  # noqa: A003
    company_id: int
    start_point_id: int
    end_point_id: int
    dropp_off_point_id: int | None
    effective_from: str
    effective_to: str
    comment: str | None
    timetable: str | None
    is_through: bool
    type: str  # noqa: A003
    container_transfer_terms: str
    container_shipment_terms: str
    container_owner: str
    prices: list[PriceResponse]
    services: list[ServicePriceResponse]

    @classmethod
    def from_model(cls, model: RouteModel) -> RouteSegmentResponse:
        return cls(
            id=model.id,
            company_id=model.company_id,
            start_point_id=model.start_point_id,
            end_point_id=model.end_point_id,
            dropp_off_point_id=model.dropp_off_point_id,
            effective_from=model.effective_from.isoformat(),
            effective_to=model.effective_to.isoformat(),
            comment=model.comment,
            timetable=model.timetable,
            is_through=model.is_through,
            type=model.type.value,
            container_transfer_terms=model.container_transfer_terms.value,
            container_shipment_terms=model.container_shipment_terms.value,
            container_owner=model.container_owner.value,
            prices=[PriceResponse.from_model(p) for p in model.prices],
            services=[ServicePriceResponse.from_model(s) for s in model.services],
        )


# ─── Services ─────────────────────────────────────────────────────────────────


class ServiceCreate(BaseModel):
    name: str
    internal_name: str
    description: str
    hint: str | None = None
    mandatory: bool = False
    default: bool = True


class ServicePatch(BaseModel):
    name: str | None = None
    internal_name: str | None = None
    description: str | None = None
    hint: str | None = None
    mandatory: bool | None = None
    default: bool | None = None


class ServiceResponse(BaseModel):
    id: int  # noqa: A003
    name: str
    internal_name: str
    description: str
    hint: str | None
    mandatory: bool
    default: bool

    @classmethod
    def from_model(cls, model: ServiceModel) -> ServiceResponse:
        return cls(
            id=model.id,
            name=model.name,
            internal_name=model.internal_name,
            description=model.description,
            hint=model.hint,
            mandatory=model.mandatory,
            default=model.default,
        )


# ─── Drop-off ─────────────────────────────────────────────────────────────────


class DropOffCreate(BaseModel):
    container_id: int
    company_id: int
    start_point_id: int | None = None
    end_point_id: int | None = None
    effective_from: str  # YYYY-MM-DD
    effective_to: str  # YYYY-MM-DD
    price: float = 0
    conversation_percents: float = 0
    currency: str


class DropOffPatch(BaseModel):
    container_id: int | None = None
    company_id: int | None = None
    start_point_id: int | None = None
    end_point_id: int | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    price: float | None = None
    conversation_percents: float | None = None
    currency: str | None = None


class DropOffResponse(BaseModel):
    id: int  # noqa: A003
    container_id: int
    company_id: int
    start_point_id: int | None
    end_point_id: int | None
    effective_from: str
    effective_to: str
    price: float
    conversation_percents: float
    currency: str

    @classmethod
    def from_model(cls, model: DropModel) -> DropOffResponse:
        return cls(
            id=model.id,
            container_id=model.container_id,
            company_id=model.company_id,
            start_point_id=model.start_point_id,
            end_point_id=model.end_point_id,
            effective_from=model.effective_from.isoformat(),
            effective_to=model.effective_to.isoformat(),
            price=model.price,
            conversation_percents=model.conversation_percents,
            currency=model.currency,
        )


# ─── Settings ──────────────────────────────────────────────────────────────────


class SettingCreate(BaseModel):
    group: str
    name: str
    description: str | None = None
    value_type: SettingType
    value: str | None = None


class SettingPatch(BaseModel):
    group: str | None = None
    name: str | None = None
    description: str | None = None
    value_type: SettingType | None = None
    value: str | None = None


class SettingResponse(BaseModel):
    id: int  # noqa: A003
    group: str
    name: str
    description: str | None
    value_type: SettingType
    value: str | None
    locked: bool = False

    @classmethod
    def from_model(cls, model: SettingModel) -> SettingResponse:
        return cls(
            id=model.id,
            group=model.group,
            name=model.name,
            description=model.description,
            value_type=model.value_type,
            value=model.value,
            locked=model.locked,
        )


# ─── Cache Policies ────────────────────────────────────────────────────────


class CachePolicyPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    ttl: int | None = Field(default=None, ge=1)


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


class CachePolicyResponse(BaseModel):
    id: int  # noqa: A003
    source: str | None
    entity: str
    enabled: bool
    ttl: int

    @classmethod
    def from_model(cls, model: CachePolicyModel) -> CachePolicyResponse:
        return cls(
            id=model.id,
            source=model.source,
            entity=model.entity,
            enabled=model.enabled,
            ttl=model.ttl,
        )
