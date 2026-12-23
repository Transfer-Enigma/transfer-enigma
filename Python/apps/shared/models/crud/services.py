from pydantic import BaseModel, field_validator
from shared.models.crud.base import strip_str


class _ServiceFieldsValidator(BaseModel):
    @field_validator("name", "internal_name", "description", "hint", mode="before", check_fields=False)
    @classmethod
    def _strip_fields(cls, value: object) -> object:
        return strip_str(value)


class ServiceCreate(_ServiceFieldsValidator):
    name: str
    internal_name: str
    description: str
    hint: str | None = None
    mandatory: bool = False
    default: bool = True


class ServicePatch(_ServiceFieldsValidator):
    name: str | None = None
    internal_name: str | None = None
    description: str | None = None
    hint: str | None = None
    mandatory: bool | None = None
    default: bool | None = None
