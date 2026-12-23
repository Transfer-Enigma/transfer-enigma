from pydantic import BaseModel, Field, field_validator, model_validator
from shared.models.lang import Lang
from shared.orm.point_synonym import PointSynonymApplyMode


def _require_plain_name(name: str, field: str) -> None:
    if "(" in name or ")" in name:
        raise ValueError(f"{field} must not contain brackets: {name!r}")


def _parse_synonyms(value: list[str]) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError("synonyms must be a JSON array of strings")
    result = list(dict.fromkeys(item.strip() for item in value if item.strip()))
    for synonym in result:
        _require_plain_name(synonym, "synonyms")
    return result


class PointSynonymCreate(BaseModel):
    lang: Lang
    origin: str = Field(min_length=1, max_length=100)
    synonyms: list[str]
    apply_mode: PointSynonymApplyMode

    @field_validator("lang", mode="before")
    @classmethod
    def normalize_lang(cls, value: str | Lang) -> str:
        return str(value).strip().upper()

    @field_validator("apply_mode", mode="before")
    @classmethod
    def normalize_apply_mode(cls, value: str | PointSynonymApplyMode) -> str:
        return str(value).strip().upper()

    @field_validator("origin", mode="before")
    @classmethod
    def normalize_origin(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("origin must be a string")
        normalized = value.strip()
        if not normalized:
            raise ValueError("origin must not be empty")
        _require_plain_name(normalized, "origin")
        return normalized

    @field_validator("synonyms", mode="before")
    @classmethod
    def parse_synonyms(cls, value: list[str]) -> list[str]:
        return _parse_synonyms(value)

    @model_validator(mode="after")
    def drop_synonyms_equal_to_origin(self) -> PointSynonymCreate:
        origin_key = self.origin.casefold()
        self.synonyms = [synonym for synonym in self.synonyms if synonym.casefold() != origin_key]
        return self


class PointSynonymPatch(BaseModel):
    lang: Lang | None = None
    origin: str | None = Field(default=None, min_length=1, max_length=100)
    synonyms: list[str] | None = None
    apply_mode: PointSynonymApplyMode | None = None

    @field_validator("lang", mode="before")
    @classmethod
    def normalize_lang(cls, value: str | Lang | None) -> str | None:
        return str(value).strip().upper() if value is not None else None

    @field_validator("apply_mode", mode="before")
    @classmethod
    def normalize_apply_mode(
        cls, value: str | PointSynonymApplyMode | None
    ) -> str | None:
        return str(value).strip().upper() if value is not None else None

    @field_validator("origin", mode="before")
    @classmethod
    def normalize_origin(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("origin must be a string")
        normalized = value.strip()
        if not normalized:
            raise ValueError("origin must not be empty")
        _require_plain_name(normalized, "origin")
        return normalized

    @field_validator("synonyms", mode="before")
    @classmethod
    def parse_synonyms(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _parse_synonyms(value)

    @model_validator(mode="after")
    def reject_explicit_nulls(self) -> PointSynonymPatch:
        """A field sent as explicit null is a client bug: reject it instead of
        silently ignoring it. Omitting the field keeps its current value."""
        null_fields = [name for name in self.model_fields_set if getattr(self, name) is None]
        if null_fields:
            raise ValueError(f"fields {sorted(null_fields)} must not be null; omit them to keep their values")
        return self
