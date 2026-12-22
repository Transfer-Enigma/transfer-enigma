from services.crud.base import CRUDBase, FilterDef
from shared.models.crud.points import PointCreate, PointPatch
from shared.orm.point import PointModel


class CRUDPoint(CRUDBase[PointModel, PointCreate, PointPatch]):
    model = PointModel
    create_schema = PointCreate
    patch_schema = PointPatch
    patch_nullable_fields = frozenset({"RU_city", "RU_country"})
    list_filters = (
        FilterDef("city", (PointModel.city,), "like", description="Filter by city"),
        FilterDef("country", (PointModel.country,), "like", description="Filter by country"),
    )


crud_points = CRUDPoint()
