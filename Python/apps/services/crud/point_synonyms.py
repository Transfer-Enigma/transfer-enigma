import json

from pydantic import BaseModel
from services.crud.base import CRUDBase
from shared.models.crud.point_synonyms import PointSynonymCreate, PointSynonymPatch
from shared.orm.point_synonym import PointSynonymModel

_DUPLICATE_DETAIL = "Point synonym with this lang, origin and apply mode already exists"


class CRUDPointSynonyms(CRUDBase[PointSynonymModel, PointSynonymCreate, PointSynonymPatch]):
    model = PointSynonymModel
    create_schema = PointSynonymCreate
    patch_schema = PointSynonymPatch
    unique_fields = ("lang", "origin", "apply_mode")
    unique_detail = _DUPLICATE_DETAIL

    def _model_dump(self, data: BaseModel) -> dict[str, object]:
        values = super()._model_dump(data)
        values["synonyms"] = json.dumps(data.model_dump()["synonyms"], ensure_ascii=False)
        return values

    def _apply_patch(self, model: PointSynonymModel, data: PointSynonymPatch) -> None:
        updates = data.model_dump(exclude_unset=True)
        effective_origin = updates.get("origin") or model.origin
        origin_key = effective_origin.casefold()
        for key, value in updates.items():
            if value is None:
                continue
            if key == "synonyms":
                value = [s for s in value if s.casefold() != origin_key]
                setattr(model, key, json.dumps(value, ensure_ascii=False))
            else:
                setattr(model, key, value)
        if "origin" in updates and "synonyms" not in updates:
            # Origin-only patch: re-filter the stored synonyms against the
            # new origin so no dead synonym-equal-to-origin entry survives.
            stored = [s for s in json.loads(model.synonyms) if s.casefold() != origin_key]
            model.synonyms = json.dumps(stored, ensure_ascii=False)


crud_point_synonyms = CRUDPointSynonyms()
