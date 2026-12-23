from services.crud.base import CRUDBase, FilterDef
from shared.models.crud.containers import ContainerCreate, ContainerPatch
from shared.orm.container import ContainerModel, ContainerType


class CRUDContainer(CRUDBase[ContainerModel, ContainerCreate, ContainerPatch]):
    model = ContainerModel
    create_schema = ContainerCreate
    patch_schema = ContainerPatch
    list_filters = (
        FilterDef("size", (ContainerModel.size,), "eq", int, "Filter by size"),
        FilterDef("type", (ContainerModel.type,), "eq", ContainerType, "Filter by type (DC/HC)"),
        FilterDef("weight_from", (ContainerModel.weight_from,), "gte", float, "Min weight"),
        FilterDef("weight_to", (ContainerModel.weight_to,), "lte", float, "Max weight"),
    )


crud_containers = CRUDContainer()
