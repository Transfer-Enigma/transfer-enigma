import datetime

from pydantic import BaseModel, field_validator
from shared.models.container_designation import format_container_designation


class CalculateFormRequest(BaseModel):
    dispatchDate: datetime.date

    departureInternalIds: list[int]
    destinationInternalIds: list[int]
    departureExternalIds: list[str]
    destinationExternalIds: list[str]

    cargoWeight: float
    containerType: str

    headTruck: bool = False
    tailTruck: bool = False
    viaAlternativePorts: bool = False

    @field_validator("containerType", mode="before")
    @classmethod
    def _normalize_container_type(cls, value: object) -> object:
        if isinstance(value, str):
            return format_container_designation(value)
        return value
