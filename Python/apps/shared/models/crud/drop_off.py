import datetime

from pydantic import BaseModel, field_validator
from shared.models.crud.base import strip_upper


class _CurrencyValidator(BaseModel):
    @field_validator("currency", mode="before", check_fields=False)
    @classmethod
    def _normalize_currency(cls, value: object) -> object:
        return strip_upper(value)


class DropOffCreate(_CurrencyValidator):
    container_id: int
    company_id: int
    start_point_id: int | None = None
    end_point_id: int | None = None
    effective_from: datetime.date
    effective_to: datetime.date
    price: float = 0
    conversation_percents: float = 0
    currency: str


class DropOffPatch(_CurrencyValidator):
    container_id: int | None = None
    company_id: int | None = None
    start_point_id: int | None = None
    end_point_id: int | None = None
    effective_from: datetime.date | None = None
    effective_to: datetime.date | None = None
    price: float | None = None
    conversation_percents: float | None = None
    currency: str | None = None
