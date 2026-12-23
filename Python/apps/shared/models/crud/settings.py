from pydantic import BaseModel, field_validator
from shared.models.crud.base import strip_str, strip_str_or_none
from shared.models.settings import SettingType


class _SettingCreateValidator(BaseModel):
    @field_validator("group", "name", mode="before", check_fields=False)
    @classmethod
    def _strip_fields(cls, value: object) -> object:
        return strip_str(value)

    @field_validator("description", "value", mode="before", check_fields=False)
    @classmethod
    def _strip_optional_fields(cls, value: object) -> object:
        return strip_str_or_none(value)


class _SettingPatchValidator(BaseModel):
    @field_validator("group", "name", "description", "value", mode="before", check_fields=False)
    @classmethod
    def _strip_fields(cls, value: object) -> object:
        return strip_str(value)


class SettingCreate(_SettingCreateValidator):
    group: str
    name: str
    description: str | None = None
    value_type: SettingType
    value: str | None = None


class SettingPatch(_SettingPatchValidator):
    group: str | None = None
    name: str | None = None
    description: str | None = None
    value_type: SettingType | None = None
    value: str | None = None
