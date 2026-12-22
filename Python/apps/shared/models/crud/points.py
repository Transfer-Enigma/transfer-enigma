from pydantic import BaseModel, field_validator
from shared.models.crud.base import strip_str, strip_str_or_none


class _PointCreateValidator(BaseModel):
    @field_validator("city", "country", mode="before", check_fields=False)
    @classmethod
    def _strip_fields(cls, value: object) -> object:
        return strip_str(value)

    @field_validator("RU_city", "RU_country", mode="before", check_fields=False)
    @classmethod
    def _strip_optional_fields(cls, value: object) -> object:
        return strip_str_or_none(value)


class _PointPatchValidator(BaseModel):
    @field_validator("city", "country", "RU_city", "RU_country", mode="before", check_fields=False)
    @classmethod
    def _strip_fields(cls, value: object) -> object:
        return strip_str(value)


class PointCreate(_PointCreateValidator):
    city: str
    country: str
    RU_city: str | None = None
    RU_country: str | None = None


class PointPatch(_PointPatchValidator):
    city: str | None = None
    country: str | None = None
    RU_city: str | None = None
    RU_country: str | None = None
