import datetime

from pydantic import BaseModel


class CalculateRequest(BaseModel):
    """Domain input for route calculation, independent of the HTTP form."""

    dispatch_date: datetime.date

    departure_internal_ids: list[int]
    destination_internal_ids: list[int]
    departure_external_ids: list[str]
    destination_external_ids: list[str]

    cargo_weight: float
    container_type: int

    head_truck: bool = False
    tail_truck: bool = False
