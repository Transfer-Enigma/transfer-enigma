from pydantic import BaseModel, field_validator
from shared.models.crud.base import strip_str, strip_upper
from shared.orm.container import ContainerType


class _ContainerFieldsValidator(BaseModel):
    @field_validator("name", mode="before", check_fields=False)
    @classmethod
    def _strip_name(cls, value: object) -> object:
        return strip_str(value)

    @field_validator("type", mode="before", check_fields=False)
    @classmethod
    def _normalize_type(cls, value: object) -> object:
        return strip_upper(value)


class ContainerCreate(_ContainerFieldsValidator):
    size: int
    weight_from: float
    weight_to: float
    name: str
    type: ContainerType  # noqa: A003


class ContainerPatch(_ContainerFieldsValidator):
    size: int | None = None
    weight_from: float | None = None
    weight_to: float | None = None
    name: str | None = None
    type: ContainerType | None = None  # noqa: A003
