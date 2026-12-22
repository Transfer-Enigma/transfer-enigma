from services.crud.base import CRUDBase, FilterDef
from shared.models.crud.drop_off import DropOffCreate, DropOffPatch
from shared.orm import DropModel


class CRUDDropOff(CRUDBase[DropModel, DropOffCreate, DropOffPatch]):
    model = DropModel
    create_schema = DropOffCreate
    patch_schema = DropOffPatch
    list_filters = (
        FilterDef("company_id", (DropModel.company_id,), "eq", int),
        FilterDef("container_id", (DropModel.container_id,), "eq", int),
    )


crud_drop_off = CRUDDropOff()
