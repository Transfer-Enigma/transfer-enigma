import json

from pydantic import BaseModel, ConfigDict
from services.point_synonyms.apply import split_trailing_port
from shared.models.errors import RouteError
from shared.models.lang import Lang
from shared.orm.point_synonym import PointSynonymModel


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
    origin: dict[str, str]
    synonyms: dict[str, list[str]]


class MergedPointsDataResponse(PointsDataResponse):
    data: list[MergedPointResponse]


class PointSynonymResponse(BaseModel):
    lang: Lang
    origin: str
    synonyms: list[str]

    @classmethod
    def from_model(cls, model: PointSynonymModel) -> PointSynonymResponse:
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
