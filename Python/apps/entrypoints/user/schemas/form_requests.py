import datetime
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ContainerRequestType = Literal["20DC", "40DC", "40HC"]
SanctionsMode = Literal["by_code", "sanctioned", "not_sanctioned", "all"]

_LEGACY_CONTAINER_TYPES = {"20": "20DC", "40": "40HC"}


class CalculateFormRequest(BaseModel):
    dispatchDate: datetime.date

    departureInternalIds: list[int]
    destinationInternalIds: list[int]
    departureExternalIds: list[str]
    destinationExternalIds: list[str]

    cargoWeight: float
    containerType: ContainerRequestType

    headTruck: bool = False
    tailTruck: bool = False
    viaAlternativePorts: bool = False
    cargoCodes: list[str] = Field(default_factory=list)
    sanctionsMode: SanctionsMode = "by_code"
    containerRental: bool = False
    rentalUsageDays: int | None = Field(default=None, ge=0)

    @field_validator("containerType", mode="before")
    @classmethod
    def _normalize_container_type(cls, value: object) -> object:
        if isinstance(value, bool):
            return value
        if isinstance(value, int):
            # Legacy JSON numbers carry only the size: 20 meant DC, 40 meant HC.
            return _LEGACY_CONTAINER_TYPES.get(str(value), value)
        if isinstance(value, str):
            normalized = value.strip().upper()
            return _LEGACY_CONTAINER_TYPES.get(normalized, normalized)
        return value

    @field_validator("cargoCodes", mode="before")
    @classmethod
    def _normalize_cargo_codes(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            raw_codes: list[object] = re.split(r"[,\s;]+", value.strip())
        elif isinstance(value, (list, tuple)):
            raw_codes = list(value)
        else:
            raise ValueError("cargoCodes must be a list or a string")
        codes: list[str] = []
        for raw in raw_codes:
            text = str(raw).replace(" ", "").replace(".", "").strip()
            if not text:
                continue
            if not text.isdigit():
                raise ValueError("cargo code must contain only digits")
            codes.append(text)
        return codes
