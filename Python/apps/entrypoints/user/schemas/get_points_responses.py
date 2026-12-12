import json

from pydantic import BaseModel, ConfigDict
from services.point_synonyms.apply import split_trailing_port
from shared.orm.point_synonym import PointSynonymLang, PointSynonymModel

from .errors import RouteError


class CompanyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int | str  # noqa: A003
    name: str


class TranslationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    country: str


class PortTranslationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str


class GroupedPortResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ids: list[int]
    external_ids: list[str]
    companies: list[CompanyResponse]
    translates: dict[str, PortTranslationResponse | None]


class GroupedPointWithPortResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ids: list[int]
    external_ids: list[str]
    companies: list[CompanyResponse]
    translates: dict[str, TranslationResponse]
    ports: list[GroupedPortResponse]


class PointsDataResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    errors: list[RouteError]
    data: list[GroupedPointWithPortResponse]


class MergedPointResponse(GroupedPointWithPortResponse):
    """A v3 point: the standard fields plus the SEARCH_MERGE fold maps."""

    origin: dict[str, str]
    synonyms: dict[str, list[str]]


class MergedPointsDataResponse(PointsDataResponse):
    data: list[MergedPointResponse]


class PointSynonymResponse(BaseModel):
    lang: PointSynonymLang
    origin: str
    synonyms: list[str]

    @classmethod
    def from_model(cls, model: PointSynonymModel) -> PointSynonymResponse:
        # Clean the names the same way the SEARCH_MERGE fold does
        # (_prepare_rule): strip the trailing "(port)" suffix, drop names
        # that become empty or equal the origin, dedupe case-insensitively.
        # Rows written through the admin CRUD are already clean; this covers
        # legacy/manual rows so they still match the frontend's plain-name
        # comparison instead of surfacing dead entries.
        origin, _gap, _suffix = split_trailing_port(model.origin)
        origin_key = origin.casefold()
        synonyms: list[str] = []
        seen: set[str] = set()
        for raw_synonym in json.loads(model.synonyms):
            name, _gap, _suffix = split_trailing_port(raw_synonym)
            key = name.casefold()
            if not name or key == origin_key or key in seen:
                continue
            seen.add(key)
            synonyms.append(name)
        return cls(lang=model.lang, origin=origin, synonyms=synonyms)
