import datetime
from typing import Literal

from pydantic import BaseModel, field_validator

ContainerRequestType = Literal["20DC", "40DC", "40HC"]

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
