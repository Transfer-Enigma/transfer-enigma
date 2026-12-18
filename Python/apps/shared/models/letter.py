import datetime

from pydantic import BaseModel


class LetterPriceInput(BaseModel):
    value: float
    currency: str
    conversation_percents: float = 0.0
    container_name: str | None = None
    container_type: str | None = None


class LetterSegmentInput(BaseModel):
    type: str | None = None  # noqa: A003
    company: str | None = None
    start: str
    end: str
    effective_from: str | None = None
    effective_to: str | None = None
    timetable: str | None = None
    comment: str | None = None
    container_substituted: bool = False
    arrived_via_alternative_port: bool = False
    price: LetterPriceInput | None = None


class LetterServiceInput(BaseModel):
    name: str
    price: float | None = None
    currency: str | None = None
    conversation_percents: float = 0.0
    checked: bool = True
    included: bool = False
    estimated: bool = False
    estimate_source_label: str | None = None
    is_rental: bool = False
    deposit_value: float | None = None
    deposit_currency: str | None = None
    rental_default_conversion: bool = False
    rental_pickup_mismatch: bool = False
    rental_pickup_name: str | None = None


class LetterRouteInput(BaseModel):
    segments: list[LetterSegmentInput] = []
    drop: LetterPriceInput | None = None
    may_be_invalid: bool = False
    services: list[LetterServiceInput] = []


class LetterProfitInput(BaseModel):
    amount: float | None = None
    currency: str = "USD"


class LetterCargoInput(BaseModel):
    sanctions_status: str | None = None
    sanctions_manual: bool = False
    guard_status: str | None = None
    assumption_value: float | None = None
    assumption_currency: str | None = None


class LetterRequest(BaseModel):
    routes: list[LetterRouteInput] = []
    sea_profit: LetterProfitInput = LetterProfitInput()
    rail_profit: LetterProfitInput = LetterProfitInput()
    drop_profit: LetterProfitInput = LetterProfitInput()
    truck_profit: LetterProfitInput = LetterProfitInput()
    hide_counterparties: bool = False
    invoice_date: datetime.date | None = None
    cargo: LetterCargoInput | None = None
