from pydantic import BaseModel, field_validator
from shared.models.crud.base import strip_str


class _NameValidator(BaseModel):
    @field_validator("name", mode="before", check_fields=False)
    @classmethod
    def _strip_name(cls, value: object) -> object:
        return strip_str(value)


class CompanyCreate(_NameValidator):
    name: str


class CompanyPatch(_NameValidator):
    name: str | None = None
